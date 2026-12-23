# frozen_string_literal: true

execute 'apt-get update --error-on=any' do
  not_if 'find /var/lib/apt/periodic -name update-success-stamp -mmin -1440 | grep -q . && ' \
         'find /var/lib/apt/lists -maxdepth 1 -name "*Packages*" | grep -q .'
end

%w[ca-certificates curl gpg chrony].each do |name|
  package name
end
