# frozen_string_literal: true

require 'json'
require 'tempfile'

module Setup
  module_function

  def run(master:, options:)
    Dir.glob('nodes/*.json').each do |path|
      host = JSON.parse(File.read(path)).fetch('host')
      next unless host.fetch('master', false) == master

      puts "Setup #{master ? 'master' : 'worker'} node: [#{host.fetch('name')}]"
      command = ['bundle', 'exec', 'itamae', 'ssh', *options,
                 '-u', host.fetch('user'), '-h', host.fetch('name'), '-j', path]
      execute(*command, 'roles/default.rb')
      next unless master
      next if options.intersect?(%w[--dry-run -n])

      export(command, 'join')
      export(command, 'config')
    end
  end

  def execute(*args, **options)
    return if system(*args, **options)

    exit($?.exitstatus || 128 + $?.termsig)
  end

  def export(command, name)
    Tempfile.create(".pitanetes_#{name}", '.') do |file|
      execute(*command, '-l', 'warn', "recipes/get_kubeadm_#{name}/default.rb", out: file)
      abort "Empty kubeadm #{name}" if file.size.zero?

      File.rename(file.path, ".pitanetes_k8s_master_#{name}")
    end
  end
end
