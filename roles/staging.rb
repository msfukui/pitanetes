# frozen_string_literal: true

require_relative '../lib/edge'

execute 'issue and serve staging certificate' do
  command Edge.certificate('staging')
end
