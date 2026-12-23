# frozen_string_literal: true

package 'containerd'

execute 'require containerd 2.x' do
  command "containerd --version | grep -Eq ' v?2[.]'"
end

directory '/etc/containerd' do
  mode '755'
end

service 'containerd' do
  action [:enable, :start]
end

file '/etc/containerd/config.toml' do
  content <<~TOML
    version = 3

    [plugins.'io.containerd.cri.v1.runtime'.containerd.runtimes.runc]
      runtime_type = "io.containerd.runc.v2"
      [plugins.'io.containerd.cri.v1.runtime'.containerd.runtimes.runc.options]
        SystemdCgroup = true
  TOML
  owner 'root'
  group 'root'
  mode '644'
  notifies :restart, 'service[containerd]', :immediately
end

execute 'check containerd CRI' do
  command "ctr plugins ls | grep -Eq '^io[.]containerd[.]grpc[.]v1[[:space:]]+cri[[:space:]].*ok[[:space:]]*$'"
end
