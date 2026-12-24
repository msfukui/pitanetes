# Cluster-only preview

Use synthetic data only. The worker root filesystem is shared with the OS.
The 2Gi local PV declaration does not enforce a disk quota. The volume is
unavailable if painty fails. Do not reuse this path for production.

On painty, confirm the path is unused. Prepare the six data directories
once before mounting the volume.

```sh
sudo mkdir /var/lib/ytsheet-preview &&
sudo install -d -m 0700 -o 33 -g 33 /var/lib/ytsheet-preview/{_core,dx3rd,gs,sw2.0,sw2.5,myth}
```

On framy, use the local cluster context from the repository root. Confirm
the hostname label and provision a read-only registry Secret named
ytsheet-pull in pitanetes-web. Set IMAGE to the approved immutable GHCR
reference. The preview configuration below disables external login and
must stay off the shared Ingress. Other cluster workloads can reach it.

```sh
kubectl get nodes -L kubernetes.io/hostname
kubectl -n pitanetes-web create secret generic ytsheet-preview \
  --from-literal='dx3rd.cgi=package set; 1;' --from-literal='gs.cgi=package set; 1;' \
  --from-literal='myth.cgi=package set; 1;' \
  --from-literal='sw2.0.cgi=package set; 1;' --from-literal='sw2.5.cgi=package set; 1;'
kubectl apply -f manifests/ytsheet2/storage.yml
kubectl -n pitanetes-web get pvc ytsheet-preview
manifests/ytsheet2/render "$IMAGE" | kubectl apply --dry-run=server -f -
manifests/ytsheet2/render "$IMAGE" | kubectl apply -f -
kubectl -n pitanetes-web rollout status deployment/ytsheet-preview --timeout=180s
kubectl -n pitanetes-web port-forward service/ytsheet-preview 18080:80
```

Check /ytsheet2/ on localhost port 18080 on framy. Save a sample sheet,
restart deployment/ytsheet-preview, reconnect port-forward and verify the
same sheet can be edited. To suspend the preview, scale the Deployment
to zero. Keep the claim and volume until recovery has been tested.

## First deployment from the Mac

As an alternative to the manual steps above, run this once from the repository root.
Use the full private image reference from the release record, including the digest.

```sh
manifests/ytsheet2/preview-from-mac "$IMAGE" msfukui-ghcr-secret-token
```

The second argument names an existing registry Secret. Omit it to use
ytsheet-pull. The command uses the lab SSH addresses for framy and painty,
checks the target resources are absent, and requests server dry runs before
creating the data directories on painty. Enter the worker sudo password
at the terminal. No credentials are copied from the Mac.

This creates a preview Secret, PV, PVC, Deployment and ClusterIP Service.
The check saves five disposable sheets, restarts only the preview Deployment,
checks that the Pod UID changed and reads the saved sheets by ID.
It leaves the preview running without an Ingress. A failure may leave
resources on the cluster. Inspect the state before continuing.

```sh
ssh ubuntu@192.168.10.191 'kubectl -n pitanetes-web get pod,pvc,svc -l app=ytsheet-preview; kubectl -n pitanetes-web get pvc ytsheet-preview; kubectl -n pitanetes-web describe pod -l app=ytsheet-preview'
```

After a successful deployment, rerun just the persistence check from the Mac
with the command below. Each run creates another five test sheets.

```sh
ssh ubuntu@192.168.10.191 'sh -s' < manifests/ytsheet2/check-preview
```
