# frozen_string_literal: true

include_recipe '../recipes/kubernetes_prerequisites'
include_recipe '../recipes/set_hostname'
include_recipe '../recipes/set_timezone'
include_recipe '../recipes/package_bases'
include_recipe '../recipes/set_ntp_server'
include_recipe '../recipes/package_containerd_io'
include_recipe '../recipes/package_kubernetes'
