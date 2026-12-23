# frozen_string_literal: true

require_relative '../../lib/edge'

execute "install Traefik #{Versions::TRAEFIK}" do
  command <<~SH
    set -eu
    #{Edge.apply(Edge.render('manifests/traefik/controller.yaml.erb'))}
    kubectl -n pitanetes-web rollout status deployment/traefik --timeout=300s
  SH
end
