# frozen_string_literal: true

require 'test/unit'
require 'tmpdir'
require 'open3'
require 'json'

class SetupTest < Test::Unit::TestCase
  def setup
    @dir = Dir.mktmpdir
    Dir.mkdir("#{@dir}/nodes")
    %w[master worker1 worker2].each_with_index do |name, i|
      host = { name: name, ip: "192.0.2.#{i + 1}", user: 'ubuntu', master: name == 'master' }
      File.write("#{@dir}/nodes/#{name}.json", JSON.generate(host: host))
    end
    File.write("#{@dir}/bundle", <<~'SH')
      #!/bin/sh
      echo "$*" >> calls
      echo "output"
      [ "$(wc -l < calls | tr -d ' ')" != "$FAIL_AT" ] || exit 42
    SH
    File.chmod(0o700, "#{@dir}/bundle")
  end

  def teardown
    FileUtils.rm_rf(@dir)
  end

  def invoke(role, *args, fail_at: nil)
    env = { 'PATH' => "#{@dir}:#{ENV.fetch('PATH')}", 'FAIL_AT' => fail_at.to_s }
    script = File.expand_path("../bin/#{role}_setup", __dir__)
    _, err, status = Open3.capture3(env, RbConfig.ruby, script, *args, chdir: @dir)
    assert_empty(err)
    @calls = File.readlines("#{@dir}/calls")
    status.exitstatus
  end

  def test_master_failure_skips_exports
    assert_equal(42, invoke('master', fail_at: 1))
    assert_equal(1, @calls.size)
  end

  def test_disabled_worker_is_skipped
    path = "#{@dir}/nodes/worker1.json"
    node = JSON.parse(File.read(path))
    node['host']['enabled'] = false
    File.write(path, JSON.generate(node))
    assert_equal(0, invoke('worker'))
    assert_equal(1, @calls.size)
    assert_include(@calls.first, '-h 192.0.2.3')
    assert_include(@calls.first, 'roles/worker.rb')
  end

  def test_master_never_exports_credentials
    assert_equal(0, invoke('master'))
    assert_equal(1, @calls.size)
    assert_include(@calls.first, 'roles/master.rb')
    assert_empty(Dir.glob("#{@dir}/.pitanetes*"))
  end

  def test_dry_run_skips_exports
    assert_equal(0, invoke('master', '--dry-run'))
    assert_equal(1, @calls.size)
    assert_include(@calls.first, '--dry-run')
  end

  def test_short_dry_run_skips_exports
    assert_equal(0, invoke('master', '-n'))
    assert_equal(1, @calls.size)
  end

  def test_worker_failure_skips_next_worker
    assert_equal(42, invoke('worker', fail_at: 1))
    assert_equal(1, @calls.size)
    assert_include(@calls.first, '-h 192.0.2.2')
  end
end
