# frozen_string_literal: true

require 'test/unit'
require 'yaml'
require_relative '../lib/edge'

class EdgeTest < Test::Unit::TestCase
  def setup
    @node = {
      metallb: { loadbalancer_ip_range: '192.168.10.240-192.168.10.250', ingress_ip: '192.168.10.240' },
      etc: { hosts: [{ name: 'framy', ip: '192.168.10.191' }, { name: 'msfukui.page', ip: '192.168.10.240' }] }
    }
  end

  def test_traefik_requests_the_configured_address_without_node_ports
    service = YAML.safe_load(Edge.render('manifests/traefik/service.yaml.erb', **Edge.pool_options(@node)))
    assert_equal('192.168.10.240', service.dig('metadata', 'annotations', 'metallb.io/loadBalancerIPs'))
    assert_false(service.dig('spec', 'allocateLoadBalancerNodePorts'))
    assert_equal([80, 443], service['spec']['ports'].map { |port| port['port'] })
  end

  def test_pool_cannot_include_a_node
    @node[:metallb][:loadbalancer_ip_range] = '192.168.10.190-192.168.10.250'
    assert_raise(RuntimeError) { Edge.pool_options(@node) }
  end

  def test_address_must_be_inside_the_pool
    @node[:metallb][:ingress_ip] = '192.168.10.239'
    assert_raise(RuntimeError) { Edge.pool_options(@node) }
  end

  def test_blog_and_root_route_to_separate_services
    ingress = YAML.safe_load(Edge.render('manifests/ingress/msfukui.ingress.yml'))
    service = YAML.safe_load(Edge.render('manifests/blog/service.yml'))
    deployment = YAML.safe_load(Edge.render('manifests/blog/deployment.yml'))
    [ingress, service, deployment].each do |resource|
      assert_equal('pitanetes-web', resource.dig('metadata', 'namespace'))
    end
    rule = ingress.dig('spec', 'rules', 0)
    assert_equal('msfukui.page', rule['host'])
    paths = rule.dig('http', 'paths').to_h { |route| [route['path'], route] }
    assert_equal('msfukui-page-service', paths.dig('/', 'backend', 'service', 'name'))
    assert_equal('Prefix', paths.dig('/blog', 'pathType'))
    backend = paths.dig('/blog', 'backend', 'service')
    assert_equal(service.dig('metadata', 'name'), backend['name'])
    port = service.dig('spec', 'ports', 0)
    assert_equal(port['port'], backend.dig('port', 'number'))
    pod = deployment.dig('spec', 'template')
    assert_equal(service.dig('spec', 'selector'), pod.dig('metadata', 'labels'))
    container = pod.dig('spec', 'containers', 0)
    assert_equal('ghcr.io/msfukui/msfukui.page:latest', container['image'])
    assert_equal(port['targetPort'], container.dig('ports', 0, 'name'))
    assert_equal(8080, container.dig('ports', 0, 'containerPort'))
    %w[readinessProbe livenessProbe].each do |probe|
      assert_equal('/blog/', container.dig(probe, 'httpGet', 'path'))
    end
  end

  def test_certificate_and_ingress_use_the_same_stage_specific_secret
    secrets = %w[staging production].map do |stage|
      script = Edge.certificate(stage)
      issuer, certificate, ingress = script.scan(/<<'MANIFEST'\n(.*?)\nMANIFEST/m).flatten.map { |doc| YAML.safe_load(doc) }
      assert_equal('traefik', issuer.dig('spec', 'acme', 'solvers', 0, 'http01', 'ingress', 'ingressClassName'))
      assert_equal(issuer.dig('metadata', 'name'), certificate.dig('spec', 'issuerRef', 'name'))
      assert_equal(certificate.dig('spec', 'dnsNames'), ingress.dig('spec', 'tls', 0, 'hosts'))
      secret = certificate.dig('spec', 'secretName')
      assert_equal(secret, ingress.dig('spec', 'tls', 0, 'secretName'))
      assert_operator(script.index("certificate/msfukui-#{stage}"), :<, script.index('kind: Ingress'))
      secret
    end
    assert_equal(2, secrets.uniq.size)
  end

  def test_production_requires_staging_before_applying_anything
    script = Edge.certificate('production')
    assert_operator(script.index('certificate/msfukui-staging'), :<, script.index('kubectl apply'))
    assert_raise(ArgumentError) { Edge.certificate('unknown') }
  end
end
