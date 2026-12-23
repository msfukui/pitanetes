# frozen_string_literal: true

require_relative '../lib/edge'

execute 'issue and serve production certificate' do
  command Edge.certificate('production')
end
