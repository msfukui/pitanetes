# frozen_string_literal: true

require 'json'

module Setup
  module_function

  def hosts
    Dir.glob('nodes/*.json').filter_map do |path|
      host = JSON.parse(File.read(path)).fetch('host')
      [path, host] if host.fetch('enabled', true)
    end
  end

  def control_plane
    masters = hosts.map(&:last).select { |host| host['master'] }
    abort 'Expected one enabled control plane' unless masters.one?

    masters.first
  end

  def run(master:, options:)
    control_plane
    hosts.each do |path, host|
      next unless host.fetch('master', false) == master

      role = master ? 'master' : 'worker'
      puts "Setup #{role} node: [#{host.fetch('name')}]"
      next if system('bundle', 'exec', 'ruby', 'bin/itamae-sudo-ws', 'ssh', *options,
                     '-u', host.fetch('user'), '-h', host.fetch('ip'), '-j', path, "roles/#{role}.rb")

      exit($?.exitstatus || 128 + $?.termsig)
    end
  end
end
