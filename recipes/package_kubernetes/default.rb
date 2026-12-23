# frozen_string_literal: true

require_relative '../../lib/cluster'

version = Cluster::VERSION
pattern = version.gsub('.', '[.]')
minor = version.split('.').first(2).join('.')
repo = "https://pkgs.k8s.io/core:/stable:/v#{minor}/deb/"
keyring = "/etc/apt/keyrings/kubernetes-v#{minor}.gpg"
packages = %w[kubeadm kubelet kubectl cri-tools]

directory '/etc/apt/keyrings' do
  mode '755'
end

execute 'install Kubernetes repository key' do
  command <<~SH
    set -eu
    tmp=$(mktemp -d)
    trap 'rm -f "$tmp/key" "$tmp/key.gpg"; rmdir "$tmp"' EXIT
    curl -fsSL --proto '=https' --proto-redir '=https' '#{repo}Release.key' -o "$tmp/key"
    gpg --batch --dearmor -o "$tmp/key.gpg" "$tmp/key"
    install -m 0644 "$tmp/key.gpg" #{keyring}
  SH
  not_if "test -s #{keyring}"
end

file '/etc/apt/sources.list.d/kubernetes.list' do
  content "deb [arch=arm64 signed-by=#{keyring}] #{repo} /\n"
  owner 'root'
  group 'root'
  mode '644'
end

installed = packages.map do |pkg|
  "dpkg-query -W -f='${db:Status-Status} ${Version}' #{pkg}:arm64 | grep -q '^installed #{pattern}-'"
end.join(' && ')

execute "install Kubernetes #{version} on arm64" do
  command <<~SH
    set -eu
    apt-get update --error-on=any
    set --
    for pkg in #{packages.join(' ')}; do
      candidate=$(apt-cache madison "$pkg:arm64" | awk '$3 ~ /^#{pattern}-/ {print $3; exit}')
      if [ -z "$candidate" ]; then
        echo "Missing $pkg:arm64 #{version} in APT" >&2
        exit 1
      fi
      set -- "$@" "$pkg:arm64=$candidate"
    done
    DEBIAN_FRONTEND=noninteractive apt-get install --no-remove -y "$@"
  SH
  not_if installed
end

execute "apt-mark hold #{packages.join(' ')}" do
  not_if packages.map { |pkg| "apt-mark showhold | grep -qx #{pkg}" }.join(' && ')
end

service 'kubelet' do
  action :enable
end

file '/etc/crictl.yaml' do
  content <<~YAML
    runtime-endpoint: unix:///run/containerd/containerd.sock
    image-endpoint: unix:///run/containerd/containerd.sock
  YAML
  owner 'root'
  group 'root'
  mode '644'
end

execute 'crictl info >/dev/null'
