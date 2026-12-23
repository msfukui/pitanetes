# frozen_string_literal: true

execute 'require Ubuntu 26.04 arm64 with cgroup v2 and swap disabled' do
  command <<~SH
    set -eu
    . /etc/os-release
    test "$ID" = ubuntu
    test "$VERSION_ID" = 26.04
    test "$(dpkg --print-architecture)" = arm64
    grep -qw memory /sys/fs/cgroup/cgroup.controllers
    test -z "$(swapon --show --noheadings)"
    ! grep -Eq '^[[:space:]]*[^#[:space:]]+[[:space:]]+[^[:space:]]+[[:space:]]+swap[[:space:]]' /etc/fstab
  SH
end

modules = %w[overlay br_netfilter]
file '/etc/modules-load.d/pitanetes.conf' do
  content modules.join("\n") + "\n"
  owner 'root'
  group 'root'
  mode '644'
end

modules.each do |name|
  execute "modprobe #{name}" do
    not_if "test -d /sys/module/#{name}"
  end
end

settings = %w[net.ipv4.ip_forward net.bridge.bridge-nf-call-iptables net.bridge.bridge-nf-call-ip6tables]
file '/etc/sysctl.d/99-pitanetes.conf' do
  content settings.map { |key| "#{key} = 1\n" }.join
  owner 'root'
  group 'root'
  mode '644'
end

execute 'sysctl -p /etc/sysctl.d/99-pitanetes.conf' do
  not_if settings.map { |key| %Q(test "$(sysctl -n #{key})" = 1) }.join(' && ')
end
