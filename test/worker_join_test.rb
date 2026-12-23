# frozen_string_literal: true

require 'test/unit'
require_relative '../lib/worker_join'

class WorkerJoinTest < Test::Unit::TestCase
  class Backend
    attr_reader :commands, :config, :source
    attr_accessor :fail_join

    def initialize
      @commands = []
    end

    def run_command(command, **)
      @commands << command
      raise 'join failed' if fail_join && command.start_with?('kubeadm join')

      Struct.new(:stdout).new("painty\n")
    end

    def send_file(source, _path)
      @source = source
      @config = JSON.parse(File.read(source))
    end
  end

  class Join < WorkerJoin
    attr_accessor :registered, :returned_endpoint
    attr_reader :calls

    def control(*args)
      (@calls ||= []) << args
      return "kubeadm join #{returned_endpoint} --token abcdef.0123456789abcdef --discovery-token-ca-cert-hash sha256:#{'a' * 64}" if args.first == 'kubeadm'
      return registered ? 'node/painty' : '' if args.include?('--ignore-not-found')

      '192.0.2.2'
    end
  end

  def setup
    @backend = Backend.new
    @join = Join.new(@backend, { 'user' => 'ubuntu', 'ip' => '192.0.2.1' }, { name: 'painty', ip: '192.0.2.2' })
    @join.returned_endpoint = '192.0.2.1:6443'
  end

  def test_new_worker_uses_short_lived_token_and_pinned_ca
    @join.run
    assert_include(@join.calls[1], '--ttl=10m')
    token = @backend.config.dig('discovery', 'bootstrapToken')
    assert_equal(['sha256:' + 'a' * 64], token['caCertHashes'])
    assert_equal('192.0.2.1:6443', token['apiServerEndpoint'])
    assert_not_include(@backend.commands.join, token['token'])
    assert_equal('label', @join.calls.last[1])
  end

  def test_registered_worker_skips_token_and_join
    @join.registered = true
    @join.run
    assert_nil(@backend.config)
    assert_false(@join.calls.any? { |args| args.include?('token') })
    assert_false(@backend.commands.any? { |command| command.start_with?('kubeadm join') })
    assert_equal('label', @join.calls.last[1])
  end

  def test_wrong_endpoint_stops_before_upload
    @join.returned_endpoint = '192.0.2.3:6443'
    assert_raise(RuntimeError) { @join.run }
    assert_nil(@backend.source)
  end

  def test_failure_cleans_up_both_copies_without_labeling
    @backend.fail_join = true
    assert_raise(RuntimeError) { @join.run }
    assert_false(File.exist?(@backend.source))
    assert_equal("rm -f /run/#{File.basename(@backend.source)}", @backend.commands.last)
    assert_false(@join.calls.any? { |args| args.include?('label') })
  end
end
