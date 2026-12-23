# frozen_string_literal: true

require_relative '../../lib/edge'

url = "https://github.com/cert-manager/cert-manager/releases/download/#{Versions::CERT_MANAGER}/cert-manager.yaml"
checksum = Versions::CERT_MANAGER_SHA256

execute "install cert-manager #{Versions::CERT_MANAGER}" do
  command <<~SH
    #{Edge.install(url, checksum)}
    for deployment in cert-manager cert-manager-cainjector cert-manager-webhook; do
      kubectl -n cert-manager rollout status deployment/$deployment --timeout=300s
    done
    kubectl wait --for=condition=Established crd/issuers.cert-manager.io crd/certificates.cert-manager.io --timeout=90s
  SH
end
