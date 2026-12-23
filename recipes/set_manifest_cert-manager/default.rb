# frozen_string_literal: true

require_relative '../../lib/edge'

url = 'https://github.com/cert-manager/cert-manager/releases/download/v1.22.0/cert-manager.yaml'
checksum = '31988d40b809e2a07393c3fbcb954601bc262fb50e2c6bfb394f8acf57a348fd'

execute 'install cert-manager v1.22.0' do
  command <<~SH
    #{Edge.install(url, checksum)}
    for deployment in cert-manager cert-manager-cainjector cert-manager-webhook; do
      kubectl -n cert-manager rollout status deployment/$deployment --timeout=300s
    done
    kubectl wait --for=condition=Established crd/issuers.cert-manager.io crd/certificates.cert-manager.io --timeout=90s
  SH
end
