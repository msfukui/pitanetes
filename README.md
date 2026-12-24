# pitanetes

Itamae recipes for a Raspberry Pi 4 Kubernetes cluster running Ubuntu Server 26.04 LTS (arm64).

## Setup

On the Mac use the Ruby version in .ruby-version, Bundler and OpenSSH.
Run commands from the repository root. Run ./bin/verify for the same
syntax, node selection and rendered resource tests as CI.

```
$ bundle config --local path vendor/bundle
$ bundle install
Fetching gem metadata from https://rubygems.org/.....
Resolving dependencies...
...
Bundled gems are installed into `./vendor/bundle`
```

### Update GitHub Actions

Install the GitHub CLI extension once with `gh extension install github/gh-actions-lock`.
Update the release tags in `.github/workflows/ci.yml`, then regenerate and verify the lock file.

```sh
gh actions-lock
gh actions-lock --no-fix
```

Review the resolved commits in `.github/workflows/actions.lock` and commit both files together.

## Prepare a node (M2)

Write Ubuntu Server 26.04 LTS (64-bit) to each SD card. Configure wired
DHCP, a unique hostname, the ubuntu account with a password for sudo and
your SSH public key. Use nodes/framy.json for the control plane and
nodes/painty.json for the worker. Keep spotty disabled. Wait for
`cloud-init status --wait` and verify `uname -m` reports aarch64. Verify SSH host keys and public-key login as
`ubuntu`. The base role preserves the SSH configuration, passwords and existing
authorized keys. It requires cgroup v2 with the memory controller and swap
disabled. Keep the DHCP reservations for framy (.191) and painty (.193).

Preview the base role separately on each node. This does not run kubeadm init
or join, contact spotty, or install monitoring.

```sh
bundle exec itamae ssh --dry-run --no-sudo -u ubuntu -h 192.168.10.191 -j nodes/framy.json roles/base.rb
bundle exec itamae ssh --dry-run --no-sudo -u ubuntu -h 192.168.10.193 -j nodes/painty.json roles/base.rb
```

For a sudo dry-run on Ubuntu 26.04, use the bundled sudo.ws executable
through the wrapper. Specinfra expects a password prompt without the
sudo-rs prefix. Enter the remote user's password at the terminal.

```sh
bundle exec ruby bin/itamae-sudo-ws ssh --dry-run -u ubuntu -h 192.168.10.193 -j nodes/painty.json roles/base.rb
```

After review, apply to one node at a time.

```sh
bundle exec ruby bin/itamae-sudo-ws ssh -u ubuntu -h 192.168.10.193 -j nodes/painty.json roles/base.rb
bundle exec ruby bin/itamae-sudo-ws ssh -u ubuntu -h 192.168.10.191 -j nodes/framy.json roles/base.rb
```

Reboot each host with `sudo reboot` after applying its role.
Match the IP address and node JSON to the target host. The role manages the containerd
configuration, enables IPv4 forwarding and uses Ubuntu's containerd 2.x.
It selects Kubernetes 1.38.0 from the signed v1.38 ARM64 repository and holds
kubeadm, kubelet, kubectl and cri-tools (crictl). Plan package upgrades separately.

After reboot, reconnect over SSH and verify the node before cluster setup.

```sh
systemctl is-active chrony containerd
systemctl is-enabled kubelet
sysctl net.ipv4.ip_forward net.bridge.bridge-nf-call-iptables net.bridge.bridge-nf-call-ip6tables
sudo crictl version
sudo crictl info
kubeadm version -o short
kubelet --version
kubectl version --client
apt-mark showhold
```

On the control plane only, run `sudo kubeadm init phase preflight --dry-run`.
Kubelet may restart until the node is initialized or joined. Monitoring is
optional and uses `roles/monitoring.rb` with separate Mackerel credentials.

## Build the cluster (M3)

Complete M2 first. Run the wrappers from the project root on the Mac.
They target enabled nodes by IP and run only the corresponding cluster role.
Verify the SSH host keys and ensure the agent can authenticate to both IPs.
The worker setup also runs OpenSSH commands on framy with BatchMode enabled.

```sh
./bin/master_setup --dry-run
./bin/worker_setup --dry-run
```

Dry-run skips token creation and the worker join block. To apply, start the
control plane first. Wait for Flannel and CoreDNS to finish rolling out.

```sh
./bin/master_setup
ssh ubuntu@192.168.10.191 kubectl get nodes -o wide
./bin/worker_setup
```

The control plane uses kubeadm v1beta4, the Pod network in `lib/cluster.rb`
and the checksum-pinned Flannel v0.29.0 manifest. The admin kubeconfig stays
on framy in `/etc/kubernetes/admin.conf` and the ubuntu user's `~/.kube/config`.
Treat SSH access to this account as cluster administrator access.
Each new worker receives a ten-minute bootstrap token and a pinned CA hash
in a temporary join configuration. Labeling runs on framy after readiness.
MetalLB, ingress and certificates are separate from M3.

If setup stops, inspect `sudo journalctl -u kubelet` on the affected node
and `kubectl get nodes -o wide` on framy. The wrappers never reset a node.
They stop on inconsistent local and API state. Resolve partial initialization
or joining before retrying. A registered worker skips joining and retries
readiness and labeling.

### Verify networking and repeatability

From the Mac, run the check on framy. It creates a temporary namespace,
tests DNS and connects from painty to a test Pod on framy by Pod IP and
Service name. It requests namespace deletion on exit.

```sh
ssh ubuntu@192.168.10.191 'sh -s' < bin/check_cluster
```

Expect only framy and painty to be Ready during M3. Repeat the setup
commands and the check after reboot to verify recovery without another
init or join.

### Add spotty later

A missing `host.enabled` defaults to true. Keep spotty disabled until its
storage is replaced and M2 is complete on 192.168.10.192. Verify its SSH
host key, set `host.enabled` to true in `nodes/spotty.json`, then repeat
`./bin/master_setup` to refresh local DNS and `./bin/worker_setup` to join it.
Disabling a node only skips provisioning. It does not remove a cluster member.

## Publish the sample (M4)

Run each stage from the Mac. The wrapper connects to the enabled control
plane as ubuntu and uses its local kubeconfig. No sudo is needed. Append
`--dry-run` to preview Itamae actions. Dry-run skips the kubectl commands.

### Controllers

```sh
./bin/edge_setup edge --dry-run
./bin/edge_setup edge
```

This installs MetalLB v0.16.2 (native L2), cert-manager v1.22.0 and
Traefik v3.8.3. The release manifests are checksum-verified. Traefik watches
Ingress resources and Secrets only in `pitanetes-web`. This stage does not
create the IP pool, LoadBalancer service or ACME accounts. The tested
kube-proxy mode is iptables. For IPVS, configure strict ARP first.

### LAN verification

Check DHCP reservations, leases and static assignments on the router.
Exclude the entire pool configured in `nodes/framy.json` from DHCP before
proceeding. For a single address use a range with identical endpoints.
Ensure existing NAT rules do not unintentionally publish the test service.
Keep the Ingress IP and the CoreDNS entry for msfukui.page consistent.

```sh
./bin/edge_setup lan
curl --noproxy '*' --resolve pitanetes.test:80:192.168.10.240 http://pitanetes.test/
ssh ubuntu@192.168.10.191 'kubectl -n pitanetes-web get service,ingress,pods'
```

The pool disables automatic allocation. Only Traefik explicitly requests
192.168.10.240. The LAN stage checks HTTP from framy. Repeat the curl test
from another LAN device to verify L2 advertisement. The sample nginx
Deployment backs `msfukui-page-service` in the dedicated namespace.

### Public HTTPS

Confirm control of msfukui.page and review the ACME contact in both Issuers.
Verify the public A record against the router WAN address and check any
AAAA record. The cluster resolves the host locally, so a successful request
from inside the LAN cannot verify public reachability. Arrange inbound TCP
80 and 443 forwarding to the Ingress IP. Keep port 80 available for HTTP-01
renewals. Do not forward SSH or Kubernetes API ports for this setup.

From a network outside the LAN, check the HTTP route using the public DNS
address before requesting a certificate.

```sh
curl -fsS -H 'Host: pitanetes.test' http://msfukui.page/
```

Run staging first. The staging certificate is intentionally untrusted by
browsers. Verify its issuer and SAN from outside the LAN.

```sh
./bin/edge_setup staging
openssl s_client -connect msfukui.page:443 -servername msfukui.page </dev/null 2>/dev/null | openssl x509 -noout -issuer -dates -ext subjectAltName
```

After reviewing staging, run production. This serves the sample on the
public hostname. Each stage waits for its own Certificate to become Ready
before changing the TLS Ingress. Production requires a Ready staging
Certificate. Reapplying staging after requesting production is blocked.

```sh
./bin/edge_setup production
ssh ubuntu@192.168.10.191 'kubectl -n pitanetes-web get certificate -o custom-columns=NAME:.metadata.name,READY:.status.conditions[0].status,EXPIRY:.status.notAfter,RENEWAL:.status.renewalTime'
```

Run `./bin/check_https lan` from the Mac after the switch. From a device
outside the LAN run `./bin/check_https external` to verify the public DNS
route, trusted certificate chain, hostname and HTTP response. The external
check uses the current network, so disconnect from the LAN first. For failures inspect `kubectl -n pitanetes-web get issuer,certificate,order,challenge`
on framy. Both certificates renew independently while present. After
production verification, retire the staging certificate and its issuer
if no longer needed. The staging readiness check is needed for any future
production setup run.

## Monitor the cluster (M5)

Run from the Mac after the sample is available.

```sh
./bin/edge_setup metrics
ssh ubuntu@192.168.10.191 'sh -s' < bin/check_metrics
```

The check queries kube-state-metrics through the Kubernetes API and expects
Ready values of 1 for framy, painty and a sample Pod. Retry after the first
scrape if the API cache is still filling. For failures inspect
`kubectl -n kube-system logs deployment/kube-state-metrics` on framy.
Only nodes and pods are watched. The service is internal, without an
Ingress. It exposes current state and does not store history or send alerts.

### Optional Mackerel host monitoring

This separate role sends host metrics and CPU temperature to Mackerel.
Use a write-enabled API key. Keep the encrypted values and encryption key
under the ignored secrets directory private. Back them up separately.
Only create a new encryption key for a new store. Enter the API key at
the hidden prompt. Avoid debug logging when handling credentials.

```sh
umask 077
test -f secrets/keys/default || bundle exec itamae-secrets newkey --base=./secrets --method=aes-random
bundle exec itamae-secrets set --base=./secrets --noecho mackerel_api_key
bundle exec ruby bin/itamae-sudo-ws ssh -u ubuntu -h 192.168.10.191 -j nodes/framy.json roles/monitoring.rb
bundle exec ruby bin/itamae-sudo-ws ssh -u ubuntu -h 192.168.10.193 -j nodes/painty.json roles/monitoring.rb
```

On each host run `systemctl is-active mackerel-agent` and
`/etc/mackerel-agent/mackerel-plugin-cpu-temperature-raspi`.
Verify recent system and cpu_temperature samples for both hosts in Mackerel.
For a failed registration inspect the service journal locally and redact
credentials before sharing logs.

## Recovery and updates

- With framy offline there is no API, scheduler or etcd quorum. Running
  workloads on painty may continue, but no replacements can be scheduled.
  Recover framy first. A fresh init creates a different cluster. Restore
  etcd and PKI from a protected backup if preserving cluster state.
- With painty offline there is no other untainted worker. Expect the sample,
  ingress and monitoring to be unavailable. Recover the node and check
  readiness, DNS, metrics and HTTPS. For a replacement, drain the old node
  if reachable, verify its identity and remove its stale Node object before
  joining a freshly prepared machine with the same name.
- On failure, inspect `kubectl get pods -A -o wide` and events in the
  affected namespace. Retry the failed stage after correcting the cause.
  For ACME, check Certificate, Order and Challenge status before retrying.
  Never rerun staging on an active production site.
- Update Ruby in .ruby-version and review Gemfile.lock. Edit application
  versions and release SHA256 digests together in lib/versions.rb. Verify
  upstream assets for ARM64. Run `./bin/verify`, review the dry run and
  reapply only the affected stage. Check rollout, metrics and HTTPS.
- For Kubernetes, validate the new pins on a fresh two-node build using
  M2 through M5. The base role is not an in-place cluster upgrade tool.
  Back up etcd, PKI, service data and configuration before rebuilding.
  Schedule downtime and check the router reservations and port forwarding
  again before switching traffic.

### Blog at https://msfukui.page/blog/

First publish the blog image with Hugo's base URL set to https://msfukui.page/blog/
and the generated files under /usr/share/nginx/html/blog. For private GHCR
access, provision the msfukui-ghcr-secret-token registry Secret in pitanetes-web.
Run the following from this checkout with kubectl targeting the production
cluster after production TLS is ready. The staging and production setup steps
also apply the shared Ingress, so prepare the blog Service before those steps
on a new cluster.

```sh
kubectl apply -f manifests/blog/
kubectl -n pitanetes-web rollout status deployment/msfukui-blog --timeout=180s
kubectl apply -f manifests/ingress/msfukui.ingress.yml
curl -fsSI https://msfukui.page/
curl -fsSIL https://msfukui.page/blog
curl -fsSI https://msfukui.page/blog/posts/
curl -fsSI https://msfukui.page/blog/images/msfukui.jpg
```

After subsequent pushes to latest, restart the pods to pull the new image.

```sh
kubectl -n pitanetes-web rollout restart deployment/msfukui-blog
kubectl -n pitanetes-web rollout status deployment/msfukui-blog --timeout=180s
```
