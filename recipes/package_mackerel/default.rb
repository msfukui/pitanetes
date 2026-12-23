# frozen_string_literal: true

require 'itamae/secrets'
require_relative '../../lib/versions'

secrets = Itamae::Secrets(File.expand_path('../../secrets', __dir__))
api_key = secrets[:mackerel_api_key].to_s.strip
raise 'Missing or invalid mackerel_api_key' unless api_key.match?(/\A[A-Za-z0-9_-]+\z/)

role = node[:host][:role]
version = Versions::MACKEREL
url = "https://github.com/mackerelio/mackerel-agent/releases/download/v#{version}/mackerel-agent_#{version}-1.systemd_arm64.deb"

execute "install mackerel-agent #{version}" do
  command <<~SH
    set -eu
    test "$(dpkg --print-architecture)" = arm64
    package=$(mktemp --suffix=.deb)
    trap 'rm -f "$package"' EXIT
    curl -fsSL --proto '=https' --proto-redir '=https' '#{url}' -o "$package"
    echo "#{Versions::MACKEREL_SHA256}  $package" | sha256sum -c -
    DEBIAN_FRONTEND=noninteractive apt-get install -y "$package"
  SH
  not_if "test \"$(dpkg-query -W -f='${Version}' mackerel-agent 2>/dev/null)\" = '#{version}-1.systemd'"
end

template '/etc/mackerel-agent/mackerel-agent.conf' do
  action :create
  path '/etc/mackerel-agent/mackerel-agent.conf'
  source './templates/etc/mackerel-agent/mackerel-agent.conf.erb'
  mode '600'
  sensitive true
  owner 'root'
  group 'root'
  variables(api_key: api_key, role: role)
end

remote_file '/etc/mackerel-agent/mackerel-plugin-cpu-temperature-raspi' do
  action :create
  path '/etc/mackerel-agent/mackerel-plugin-cpu-temperature-raspi'
  source './files/etc/mackerel-agent/mackerel-plugin-cpu-temperature-raspi'
  mode '755'
  owner 'root'
  group 'root'
end

service 'mackerel-agent' do
  action %i[enable start]
  subscribes :restart, 'template[/etc/mackerel-agent/mackerel-agent.conf]'
end
