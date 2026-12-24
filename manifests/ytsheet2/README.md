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
