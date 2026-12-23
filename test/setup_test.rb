# frozen_string_literal: true

require 'test/unit'
require 'tmpdir'
require 'open3'
require 'json'

class SetupTest < Test::Unit::TestCase
  def setup
    @dir = Dir.mktmpdir
    Dir.mkdir("#{@dir}/nodes")
    %w[master worker1 worker2].each do |name|
      host = { name: name, user: 'ubuntu', master: name == 'master' }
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

  def test_join_failure_preserves_previous_file_and_skips_config
    path = "#{@dir}/.pitanetes_k8s_master_join"
    File.write(path, 'previous')
    assert_equal(42, invoke('master', fail_at: 2))
    assert_equal(2, @calls.size)
    assert_equal('previous', File.read(path))
  end

  def test_config_failure_propagates
    assert_equal(42, invoke('master', fail_at: 3))
    assert_false(File.exist?("#{@dir}/.pitanetes_k8s_master_config"))
  end

  def test_master_exports_private_files
    assert_equal(0, invoke('master'))
    %w[join config].each do |name|
      path = "#{@dir}/.pitanetes_k8s_master_#{name}"
      assert_equal(0o600, File.stat(path).mode & 0o777)
      assert_equal("output\n", File.read(path))
    end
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
    assert_include(@calls.first, '-h worker1')
  end
end
