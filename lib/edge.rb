# frozen_string_literal: true

require 'erb'
require 'ipaddr'
require_relative 'versions'

module Edge
  module_function

  def render(path, **vars)
    ERB.new(File.read(File.expand_path("../#{path}", __dir__))).result_with_hash(versions: Versions, **vars)
  end

  def pool_options(node)
    pool = node[:metallb][:loadbalancer_ip_range]
    ip = node[:metallb][:ingress_ip]
    first, last = pool.split('-', 2)
    addresses = [first, last, ip].map do |address|
      raise 'Expected an IPv4 address' unless address&.match?(/\A[0-9.]+\z/)

      IPAddr.new(address)
    end
    range = addresses[0]..addresses[1]
    raise 'Ingress IP outside the MetalLB pool' unless range.cover?(addresses.last)

    if node[:etc][:hosts].any? { |host| !host[:name].include?('.') && range.cover?(IPAddr.new(host[:ip])) }
      raise 'MetalLB pool overlaps a node address'
    end

    { pool: pool, ip: ip }
  end

  def apply(yaml)
    <<~SH
      kubectl apply -f - <<'MANIFEST'
      #{yaml.rstrip}
      MANIFEST
    SH
  end

  def certificate(stage)
    case stage
    when 'staging'
      issuer = 'manifests/sample/letsencrypt-staging.issuer.sample.yml'
      secret = 'msfukui-staging-tls'
      check = <<~SH
        existing=$(kubectl -n pitanetes-web get certificate msfukui-production --ignore-not-found -o name)
        test -z "$existing" || { echo 'Production certificate already requested' >&2; exit 1; }
      SH
    when 'production'
      issuer = 'manifests/cert-manager/msfukui.issuer.yml'
      secret = 'msfukui-ingress-tls'
      check = 'kubectl -n pitanetes-web wait --for=condition=Ready certificate/msfukui-staging --timeout=10s'
    else
      raise ArgumentError, 'Unknown certificate stage'
    end

    ingress = render('manifests/ingress/msfukui.ingress.yml').sub('msfukui-ingress-tls', secret)
    <<~SH
      set -eu
      #{check}
      #{apply(render(issuer))}
      kubectl -n pitanetes-web wait --for=condition=Ready issuer/msfukui-letsencrypt-#{stage} --timeout=180s
      #{apply(render('manifests/cert-manager/certificate.yaml.erb', stage: stage, secret: secret))}
      kubectl -n pitanetes-web wait --for=condition=Ready certificate/msfukui-#{stage} --timeout=600s
      #{apply(ingress)}
    SH
  end

  def install(url, checksum)
    <<~SH
      set -eu
      manifest=$(mktemp)
      trap 'rm -f "$manifest"' EXIT
      curl -fsSL --proto '=https' --proto-redir '=https' '#{url}' -o "$manifest"
      echo '#{checksum}  '"$manifest" | sha256sum -c -
      kubectl apply --server-side -f "$manifest"
    SH
  end
end
