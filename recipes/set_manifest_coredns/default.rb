# frozen_string_literal: true

require_relative '../../lib/setup'

enabled = Setup.hosts.map { |_, host| host.fetch('name') }
hosts = node[:etc][:hosts].select { |host| enabled.include?(host[:name]) || host[:name].include?('.') }

execute 'configure local CoreDNS records' do
  command <<~SH
    set -eu
    export KUBECONFIG=/etc/kubernetes/admin.conf
    python3 - <<'PY'
    import json
    import subprocess

    kubectl = ['kubectl', '-n', 'kube-system']
    config = json.loads(subprocess.check_output(kubectl + ['get', 'configmap', 'coredns', '-o', 'json']))
    corefile = config['data']['Corefile']
    start, end = '    # BEGIN pitanetes', '    # END pitanetes'
    if start in corefile:
        before, rest = corefile.split(start, 1)
        _, after = rest.split(end + '\\n', 1)
        corefile = before + after
    anchor = '    kubernetes cluster.local'
    if corefile.count(anchor) != 1 or 'hosts {' in corefile:
        raise SystemExit('Unexpected Corefile, inspect it before changing local DNS records')
    records = #{JSON.generate(hosts.map { |h| "#{h[:ip]} #{h[:name]}" })}
    block = [start, '    hosts {', *['        ' + r for r in records], '        fallthrough', '    }', end, '']
    updated = corefile.replace(anchor, '\\n'.join(block) + anchor)
    if updated != config['data']['Corefile']:
        config['data']['Corefile'] = updated
        subprocess.run(kubectl + ['replace', '-f', '-'], input=json.dumps(config), text=True, check=True)
    PY
    kubectl -n kube-system rollout status deployment/coredns --timeout=180s
  SH
end
