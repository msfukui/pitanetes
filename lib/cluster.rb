# frozen_string_literal: true

require_relative 'versions'

module Cluster
  VERSION = Versions::KUBERNETES
  POD_CIDR = '10.244.0.0/16'
end
