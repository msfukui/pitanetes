# pitanetes

Itamae recipes for a Raspberry Pi 4 Kubernetes cluster running Ubuntu Server 26.04 LTS (arm64).

## Setup

```
$ bundle config --local path vendor/bundle
$ bundle install
Fetching gem metadata from https://rubygems.org/.....
Resolving dependencies...
...
Bundled gems are installed into `./vendor/bundle`
```

## Prepare a node (M2)

Start with a fresh Ubuntu image. Verify SSH host keys and public-key login as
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

After review, use the wrapper without `--dry-run` for one node at a time.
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

## Configuration

### Hosts

Set the IP Address to fixed with the Wi-Fi router, etc.

See `nodes/[hostname].json` for the settings.

### Node

Prepare the file as `nodes/[hostname].json`.

example:

* control-plane node

    ```
    {
      "host": {
        "name": "framy",
        "user": "ubuntu",
        "ip": "192.168.10.191",
        "timezone": "Asia/Tokyo",
        "master": true,
        "role": "pitanetes:master"
      },
      "etc": {
        "hosts": [
          { "name": "framy", "ip": "192.168.10.191" },
          { "name": "spotty", "ip": "192.168.10.192" },
          { "name": "painty", "ip": "192.168.10.193" },
          { "name": "msfukui.page", "ip": "192.168.10.240" }
        ]
      },
      "metallb": {
        "ingress_ip": "192.168.10.240",
        "loadbalancer_ip_range": "192.168.10.240-192.168.10.250"
      },
      "recipes": [
        "base.rb",
        "master.rb"
      ]
    }
    ```

* worker node

    ```
    {
      "host": {
        "name": "spotty",
        "enabled": false,
        "user": "ubuntu",
        "ip": "192.168.10.192",
        "timezone": "Asia/Tokyo",
        "master": false,
        "role": "pitanetes:worker"
      },
      "recipes": [
        "base.rb",
        "worker.rb"
      ]
    }
    ```

### Secret keys

#### mackerel api key

```
$ bundle exec itamae-secrets set --base=./secrets mackerel_apikey ********
```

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

## Recipe etc

### Test

Wether the command `itamae` a works:

```
$ bundle exec itamae ssh -l warn -u ubuntu -h framy -j nodes/framy.json recipes/test/default.rb
"host_inventory":
{
  "platform": "ubuntu",
  "platform_version": "20.04",
  "hostname": "framy"
}
"node":
{
  "host": {
    "name": "framy",
    "user": "ubuntu"
  }
}
```

### Set ddclient for Dynamic DNS (Google Domains)

Set username and password in advance by the following method.

```
$ bundle exec itamae-secrets set --base=./secrets ddclient_username ********
$ bundle exec itamae-secrets set --base=./secrets ddclient_password ********
```

Moreover:

```
$ bundle exec itamae ssh -u ubuntu -h framy -j nodes/framy.json recipes/package_ddclient/default.rb
 INFO : Starting Itamae...
 INFO : Loading node data from /Users/msfukui/projects/pitanetes/nodes/framy.json...
 INFO : Recipe: /Users/msfukui/projects/pitanetes/recipes/package_ddclient/default.rb
 INFO :   package[ddclient] installed will change from 'false' to 'true'
 INFO :   template[/etc/ddclient.conf] modified will change from 'false' to 'true'
 ...
 INFO :   Notifying restart to service resource 'ddclient' (delayed)
 INFO :   (because it subscribes this resource)
 INFO :   remote_file[/etc/default/ddclient] modified will change from 'false' to 'true'
 ...
 INFO :   Notifying restart to service resource 'ddclient' (delayed)
 INFO :   (because it subscribes this resource)
```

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

## Feature

* automate firmware settings and reboot

* migrate from itamae to mitamae & hocho

* test code with `serverspec`

...

## Reference

### itamae

* itamae

    https://github.com/itamae-kitchen/itamae

* mitamae

    https://github.com/itamae-kitchen/mitamae

* hocho

    https://github.com/sorah/hocho

* itamae-secrets

    https://github.com/sorah/itamae-secrets

* サーバーのプロビジョニングをmitamae + hochoでやる方法 - Qiita

    https://qiita.com/k0kubun/items/f6a5ccc649a25fc61351

* Chef脱落者が、Itamaeで快適インフラ生活する話 - Qiita

    https://qiita.com/zaru/items/8ae6182e544aac6f6d79

* ようやく itamae の使い方が固まってきたのでメモ - えいのうにっき

    https://blog.a-know.me/entry/2018/01/24/221051

* マネーフォワードのItamae Tips

    https://moneyforward.com/engineers_blog/2017/04/11/itamae-tips/

* itamae実践Tips - Qiita

    https://qiita.com/sue445/items/b67b0e7209a7fae1a52a

### Raspberry Pie

* 自宅にKubernetesクラスター『おうちKubernetes』を作ってみた

    https://eng-blog.iij.ad.jp/archives/6304

    この記事がきっかけで環境を作る気持ちになりました。

* Raspberry Pi 4にUbuntu 20.04 LTSとDockerをインストールする - Qiita

    https://qiita.com/yuyakato/items/ff7b23f9cee42c937ba9

* GPIO - Raspberry Pie Documentation

    https://www.raspberrypi.org/documentation/usage/gpio/

    ピンの意味からわかっていなかったので、ラックのファンの配線を指す際の参考になりました。

* ラズパイkubernetes構築メモ

    https://blog.tsuchinokometal.com/2021/raspberrypi_k8s/

    構築タイミングや対象OSが近くて参考になりました。

* Raspbian初期設定(RaspberryPi4)

    https://qiita.com/legitwhiz/items/bc897259b27f3c0e7aa0

    Raspbian は結局使わなかったですが、config の記述が参考になります。

### Docker, Kubanetes

* Install Docker Engine on Ubuntu | docker docs

    https://docs.docker.com/engine/install/ubuntu/

* Container runtimes | Kubernetes

    https://kubernetes.io/docs/setup/production-environment/container-runtimes/

* Installing kubeadm | Kubernetes

    https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/install-kubeadm/

    日本語のドキュメントにある「iptablesがnftablesバックエンドを使用しないようにする」という記載 (https://kubernetes.io/ja/docs/setup/production-environment/tools/kubeadm/install-kubeadm/#iptables%E3%81%8Cnftables%E3%83%90%E3%83%83%E3%82%AF%E3%82%A8%E3%83%B3%E3%83%89%E3%82%92%E4%BD%BF%E7%94%A8%E3%81%97%E3%81%AA%E3%81%84%E3%82%88%E3%81%86%E3%81%AB%E3%81%99%E3%82%8B) は 1.17 以降では不要な対応みたいです。

    英語版からは該当の記述は削除されていました。(2021-02-11 現在)

    c.f. http://otake.knowd2.com/drupal-rotake/?q=node/203

* Kubernetesの Service についてまとめてみた - Qiita

    https://qiita.com/kouares/items/94a073baed9dffe86ea0

* k8sのノードをアップデートする - Qiita

    https://qiita.com/murata-tomohide/items/19ce618bc4e431954f5b

* kubeadm のアップグレード | Kubernetes

    https://kubernetes.io/docs/reference/setup-tools/kubeadm/kubeadm-upgrade/

* kubeadmのトラブルシューティング | Kubernetes

    https://kubernetes.io/ja/docs/setup/production-environment/tools/kubeadm/troubleshooting-kubeadm/

* RaspberryPi上のkubernetes(kubeadm)をアップグレード

    https://qiita.com/yasthon/items/10239c8b70bf19055e2d

* kubernetesのコンテナランタイムをdockerからcontainerdに変更する

    https://qiita.com/yasthon/items/31c1870d2fd2d6dd864a

* Network Plugins | Kubernetes

    https://kubernetes.io/docs/concepts/extend-kubernetes/compute-storage-net/network-plugins/

    v1.24 にアップグレードした際,  --network-plugin オプションが廃止されていて kubelet が起動しなかったので, /var/lib/kubelet/kubeadm-flags.env を編集して該当の記載を削除しました。

### flannel

https://github.com/flannel-io/flannel

flannel のリポジトリはパスが変更になっていました。(古いパスからもリダイレクトされます)

### MetalLB

https://metallb.universe.tf

* MetalLB installation

    https://metallb.universe.tf/installation/

* MetalLB configuration

    https://metallb.universe.tf/configuration/

### Traefik

https://doc.traefik.io/traefik/reference/install-configuration/providers/kubernetes/kubernetes-ingress/

### cert-manager

https://cert-manager.io

* Installation / Kubernetes

    https://cert-manager.io/docs/installation/kubernetes/

* Tutorials / Securing NGINX-ingress

    https://cert-manager.io/docs/tutorials/acme/ingress/

* Configuration / ACME

    https://cert-manager.io/docs/configuration/acme/

*  FAQ / Troubleshooting Issuing ACME Certificates

    https://cert-manager.io/docs/faq/acme/

### Observation

* mackerel

    https://mackerel.io

### Dynamic DNS

* ダイナミック DNS - Google Domains ヘルプ

    https://support.google.com/domains/answer/6147083?hl=ja&ref_topic=9018335

* ddclientでGoogle DomainsのDDNSを更新する方法

    https://www.uchidigi.com/2020/01/ddclient-google-ddns.html

### CoreDNS

* CoreDNS Manual

    https://coredns.io/manual/toc/

    ログは設定するとデフォルトでは標準出力される、など。

* Docker によるDNS サーバーのデプロイ - vertual pantry

    https://blog.vpantry.net/2020/04/coredns/

    コンテナで DNS を提供したかったので参考にさせていただきました。

* Ubuntu: How To Free Up Port 53, Used By systemd-resolved

    https://www.linuxuprising.com/2020/07/ubuntu-how-to-free-up-port-53-used-by.html

    設定変更後、サーバを再起動したくなかったので、その箇所を除いて参考にしました。

* Ubuntu18.04のDNSリゾルバをsystemd-resolvedからdnsmasqに変更する - ぶていのログでぶログ

    https://tech.buty4649.net/entry/2018/10/13/130045

    `sudo systemctl restart systemd-resolved` で systemd-resolved を再起動するところだけを参考にしました。
