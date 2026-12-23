# frozen_string_literal: true

require_relative '../../lib/cluster'

host = node[:host]
user = host[:user]
config = '/etc/kubernetes/pitanetes-init.yaml'

template config do
  source 'templates/init.yaml.erb'
  owner 'root'
  group 'root'
  mode '600'
  variables(host: host, version: Cluster::VERSION, cidr: Cluster::POD_CIDR)
end

execute 'initialize control plane' do
  command <<~SH
    set -eu
    test "$(hostname)" = '#{host[:name]}'
    if [ -e /etc/kubernetes/pki/ca.key ] || [ -e /etc/kubernetes/kubelet.conf ] ||
       [ -e /etc/kubernetes/manifests/kube-apiserver.yaml ] || [ -d /var/lib/etcd/member ]; then
      echo 'Partial control plane detected. Inspect kubeadm state before retrying.' >&2
      exit 1
    fi
    kubeadm init --config #{config} --skip-token-print
  SH
  not_if 'test -s /etc/kubernetes/admin.conf'
end

execute 'verify control plane' do
  command "kubectl --kubeconfig=/etc/kubernetes/admin.conf get node #{host[:name]}"
end

directory "/home/#{user}/.kube" do
  mode '700'
  owner user
  group user
end

execute 'install local admin kubeconfig' do
  command "install -m 600 -o #{user} -g #{user} /etc/kubernetes/admin.conf /home/#{user}/.kube/config"
  not_if "cmp -s /etc/kubernetes/admin.conf /home/#{user}/.kube/config && " \
         "test \"$(stat -c %U:%G:%a /home/#{user}/.kube/config)\" = #{user}:#{user}:600"
end
