# frozen_string_literal: true

require 'test/unit'
require 'yaml'
require 'json'
require_relative '../lib/cluster'
require_relative '../lib/edge'

class ManifestsTest < Test::Unit::TestCase
  def test_node_addresses_and_control_plane
    hosts = Dir['nodes/*.json'].map { |path| JSON.parse(File.read(path)).fetch('host') }
    assert_equal(hosts.size, hosts.map { |host| IPAddr.new(host.fetch('ip')) }.uniq.size)
    assert_equal(['framy'], hosts.select { |host| host.fetch('enabled', true) && host['master'] }.map { |h| h['name'] })
  end

  def test_metrics_only_watches_nodes_and_pods
    rules = YAML.safe_load_file('manifests/kube-state-metrics/cluster-role.yaml').fetch('rules')
    assert_equal([{ 'apiGroups' => [''], 'resources' => %w[nodes pods], 'verbs' => %w[list watch] }], rules)
    deployment = YAML.safe_load(Edge.render('manifests/kube-state-metrics/deployment.yaml.erb'))
    assert_equal(['--resources=nodes,pods'], deployment.dig('spec', 'template', 'spec', 'containers', 0, 'args'))
  end

  def test_rendered_resources
    node = JSON.parse(File.read('nodes/framy.json'), symbolize_names: true)
    @host = node.fetch(:host)
    @version = Cluster::VERSION
    @cidr = Cluster::POD_CIDR
    options = Edge.pool_options(node).merge(stage: 'staging', secret: 'test-tls')
    Dir['{manifests,recipes}/**/*.{yaml,yml}{,.erb}'].each do |path|
      yaml = if path.end_with?('/init.yaml.erb')
               ERB.new(File.read(path)).result(binding)
             else
               Edge.render(path, **options)
             end
      YAML.load_stream(yaml).each do |resource|
        %w[apiVersion kind].each { |key| assert_kind_of(String, resource.fetch(key), path) }
        assert_not_equal('Secret', resource['kind'], path)
        next unless resource['kind'] == 'Deployment'

        resource.dig('spec', 'template', 'spec', 'containers').each do |container|
          if path == 'manifests/blog/deployment.yml' && container['name'] == 'msfukui-blog'
            assert_equal('ghcr.io/msfukui/msfukui.page:latest', container.fetch('image'))
            assert_equal('Always', container.fetch('imagePullPolicy'))
          else
            assert_match(/:(?!latest\z)[^:\/\s]+\z/, container.fetch('image'), path)
          end
        end
      end
    end
  end
end
