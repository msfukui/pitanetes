# frozen_string_literal: true

require_relative '../../lib/edge'

url = 'https://raw.githubusercontent.com/metallb/metallb/v0.16.2/config/manifests/metallb-native.yaml'
checksum = 'e5f7c268f114c446dc60aaad71b7cabf861f637743e033e354d7d48592807c6d'

execute 'install MetalLB v0.16.2' do
  command <<~SH
    #{Edge.install(url, checksum)}
    kubectl -n metallb-system rollout status deployment/controller --timeout=300s
    kubectl -n metallb-system rollout status daemonset/speaker --timeout=300s
    kubectl wait --for=condition=Established crd/ipaddresspools.metallb.io crd/l2advertisements.metallb.io --timeout=90s
  SH
end
