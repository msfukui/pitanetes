# frozen_string_literal: true

timezone = node[:host][:timezone]
execute "timedatectl set-timezone #{timezone}" do
  not_if "test \"$(timedatectl show -p Timezone --value)\" = '#{timezone}'"
end
