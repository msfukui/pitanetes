# frozen_string_literal: true

require_relative '../../lib/edge'

url = "https://raw.githubusercontent.com/metallb/metallb/#{Versions::METALLB}/config/manifests/metallb-native.yaml"
checksum = Versions::METALLB_SHA256

execute "install MetalLB #{Versions::METALLB}" do
  command <<~SH
    #{Edge.install(url, checksum)}
    kubectl -n metallb-system rollout status deployment/controller --timeout=300s
    kubectl -n metallb-system rollout status daemonset/speaker --timeout=300s
    kubectl wait --for=condition=Established crd/ipaddresspools.metallb.io crd/l2advertisements.metallb.io --timeout=90s
  SH
end
