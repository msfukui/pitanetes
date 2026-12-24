# frozen_string_literal: true

require 'test/unit'
require 'yaml'
require 'open3'

class YtsheetPreviewTest < Test::Unit::TestCase
  def test_preview_is_internal_and_persists_each_data_directory
    image = "ghcr.io/example/cgi@sha256:#{'a' * 64}"
    output, status = Open3.capture2('manifests/ytsheet2/render', image)
    assert_predicate(status, :success?)
    resources = YAML.load_stream(output)
    assert_equal(%w[Deployment Service], resources.map { |r| r['kind'] })
    deployment, service = resources.map { |r| r['spec'] }
    assert_equal(1, deployment['replicas'])
    assert_equal('Recreate', deployment.dig('strategy', 'type'))
    assert_equal('ClusterIP', service.fetch('type', 'ClusterIP'))
    assert_equal(service['selector'], deployment.dig('template', 'metadata', 'labels'))
    web = deployment.dig('template', 'spec', 'containers', 0)
    assert_equal(image, web['image'])
    mounts = web['volumeMounts'].select { |m| m['name'] == 'data' }
    assert_equal(%w[_core dx3rd gs sw2.0 sw2.5 myth], mounts.map { |m| m['subPath'] })
  end

  def test_preview_helpers_parse
    { 'bash' => 'preview-from-mac', 'sh' => 'check-preview' }.each do |shell, file|
      assert(system(shell, '-n', "manifests/ytsheet2/#{file}"))
    end
  end

  def test_setup_stops_before_ssh_for_an_invalid_secret
    image = "ghcr.io/example/cgi@sha256:#{'b' * 64}"
    output, status = Open3.capture2e('manifests/ytsheet2/preview-from-mac', image, 'other')
    assert_false(status.success?)
    assert_match(/Unsupported pull Secret/, output)
  end

  def test_preview_rejects_mutable_tag
    output, status = Open3.capture2e('manifests/ytsheet2/render', 'ghcr.io/example/cgi:latest')
    assert_false(status.success?)
    assert_match(/Usage/, output)
  end
end
