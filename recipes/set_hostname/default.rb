# frozen_string_literal: true

host = node[:host][:name]
execute "hostnamectl set-hostname #{host}" do
  not_if "test \"$(hostnamectl --static)\" = '#{host}'"
end
