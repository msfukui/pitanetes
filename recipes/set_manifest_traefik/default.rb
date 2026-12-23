# frozen_string_literal: true

require_relative '../../lib/edge'

execute 'install Traefik v3.8.3' do
  command <<~SH
    set -eu
    #{Edge.apply(Edge.render('manifests/traefik/controller.yaml'))}
    kubectl -n pitanetes-web rollout status deployment/traefik --timeout=300s
  SH
end
