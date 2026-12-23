# frozen_string_literal: true

require_relative '../lib/edge'

files = %w[service-account.yaml cluster-role.yaml cluster-role-binding.yaml service.yaml deployment.yaml.erb]
resources = files.map { |file| Edge.render("manifests/kube-state-metrics/#{file}") }

execute "install kube-state-metrics #{Versions::KUBE_STATE_METRICS}" do
  command <<~SH
    set -eu
    #{Edge.apply(resources.join("\n---\n"))}
    kubectl -n kube-system rollout status deployment/kube-state-metrics --timeout=240s
  SH
end
