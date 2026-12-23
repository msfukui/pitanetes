# frozen_string_literal: true

require_relative '../lib/edge'

options = Edge.pool_options(node)
pool = 'recipes/set_manifest_metallb/templates/manifests/pitanetes/metallb/MetalLB-L2.yml.erb'

execute 'configure MetalLB and the Traefik service' do
  command <<~SH
    set -eu
    #{Edge.apply(Edge.render(pool, **options))}
    #{Edge.apply(Edge.render('manifests/traefik/service.yaml.erb', **options))}
    kubectl -n pitanetes-web wait --for='jsonpath={.status.loadBalancer.ingress[0].ip}=#{options[:ip]}' service/traefik --timeout=120s
  SH
end

execute 'verify sample via the LAN address' do
  command <<~SH
    set -eu
    #{Edge.apply(Edge.render('manifests/sample/nginx.deployment.sample.yml.erb'))}
    #{Edge.apply(Edge.render('manifests/sample/nginx.service.sample.yml'))}
    #{Edge.apply(Edge.render('manifests/sample/nginx.ingress.sample.yml'))}
    kubectl -n pitanetes-web rollout status deployment/sample --timeout=180s
    curl -fsS --noproxy '*' --retry 8 --retry-all-errors --retry-delay 3 --max-time 8 \
      --resolve pitanetes.test:80:#{options[:ip]} http://pitanetes.test/ -o /dev/null
  SH
end
