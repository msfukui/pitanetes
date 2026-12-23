# frozen_string_literal: true

require_relative '../../lib/cluster'

version = Versions::FLANNEL
checksum = Versions::FLANNEL_SHA256

execute "apply Flannel #{version}" do
  command <<~SH
    set -eu
    export KUBECONFIG=/etc/kubernetes/admin.conf
    manifest=$(mktemp)
    trap 'rm -f "$manifest"' EXIT
    curl -fsSL --proto '=https' --proto-redir '=https' \
      https://github.com/flannel-io/flannel/releases/download/#{version}/kube-flannel.yml -o "$manifest"
    echo "#{checksum}  $manifest" | sha256sum -c -
    grep -Fq '"Network": "#{Cluster::POD_CIDR}"' "$manifest"
    kubectl apply -f "$manifest"
    kubectl -n kube-flannel rollout status daemonset/kube-flannel-ds --timeout=180s
  SH
end
