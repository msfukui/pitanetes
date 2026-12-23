# frozen_string_literal: true

service 'chrony' do
  action [:enable, :start]
end
