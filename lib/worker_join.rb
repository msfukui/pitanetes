# frozen_string_literal: true

require 'json'
require 'open3'
require 'shellwords'
require 'tempfile'

class WorkerJoin
  def initialize(backend, master, worker, ssh_config: nil)
    @backend = backend
    @worker = worker
    @endpoint = "#{master.fetch('ip')}:6443"
    @ssh = %w[ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes]
    @ssh += ['-F', ssh_config] if ssh_config
    @ssh << "#{master.fetch('user')}@#{master.fetch('ip')}"
  end

  def run
    name = @worker.fetch(:name)
    raise 'Wrong worker host' unless @backend.run_command('hostname').stdout.strip == name

    registered = control('kubectl', 'get', 'node', name, '--ignore-not-found', '-o', 'name')
    if registered.empty?
      @backend.run_command('test ! -e /etc/kubernetes/kubelet.conf && ' \
                           'test ! -e /etc/kubernetes/bootstrap-kubelet.conf && ' \
                           'test ! -e /etc/kubernetes/pki/ca.crt')
      join
    else
      @backend.run_command('test -s /etc/kubernetes/kubelet.conf')
    end

    control('kubectl', 'wait', '--for=condition=Ready', "node/#{name}", '--timeout=180s')
    address = control('kubectl', 'get', 'node', name, '-o',
                      'jsonpath={.status.addresses[?(@.type=="InternalIP")].address}')
    raise "Unexpected InternalIP for #{name}" unless address.split.include?(@worker.fetch(:ip))

    control('kubectl', 'label', 'node', name, 'node-role.kubernetes.io/worker=', '--overwrite')
  end

  private

  def control(*args)
    output, status = Open3.capture2(*@ssh, Shellwords.join(args))
    raise "Control plane command failed: #{args.first(2).join(' ')}" unless status.success?

    output.strip
  end

  def join
    command = control('kubeadm', 'token', 'create', '--ttl=10m', '--print-join-command',
                      '--kubeconfig=.kube/config')
    config = join_config(command)
    Tempfile.create('pitanetes-join') do |file|
      file.write(JSON.generate(config))
      file.flush
      path = "/run/#{File.basename(file.path)}"
      begin
        @backend.send_file(file.path, path)
        @backend.run_command("kubeadm join --config #{path}")
      ensure
        @backend.run_command("rm -f #{path}", error: false)
      end
    end
  end

  def join_config(command)
    words = command.split
    unless words.size == 7 && words.first(4) == ['kubeadm', 'join', @endpoint, '--token'] &&
           words[4].match?(/\A[a-z0-9]{6}\.[a-z0-9]{16}\z/) &&
           words[5] == '--discovery-token-ca-cert-hash' && words[6].match?(/\Asha256:[a-f0-9]{64}\z/)
      raise 'Unexpected kubeadm join parameters'
    end

    {
      apiVersion: 'kubeadm.k8s.io/v1beta4', kind: 'JoinConfiguration',
      nodeRegistration: { name: @worker.fetch(:name), criSocket: 'unix:///run/containerd/containerd.sock' },
      discovery: { bootstrapToken: { apiServerEndpoint: @endpoint, token: words[4], caCertHashes: [words[6]] } }
    }
  end
end
