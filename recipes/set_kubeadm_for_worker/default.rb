# frozen_string_literal: true

require_relative '../../lib/setup'
require_relative '../../lib/worker_join'

worker = node[:host]
if worker.fetch(:enabled, true)
  join = WorkerJoin.new(runner.backend, Setup.control_plane, worker, ssh_config: runner.options[:ssh_config])
  local_ruby_block "join and label #{worker[:name]}" do
    block { join.run }
  end
end
