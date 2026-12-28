require 'yaml'

config = '/etc/transmission-rss.conf'
unless File.file?(config)
  url = ENV['RSS_URL'].to_s
  abort 'Mount /etc/transmission-rss.conf or set RSS_URL' if url.empty? || url == '**None**'

  feed = { 'url' => url, 'download_path' => ENV.fetch('TRANSMISSION_DOWNLOAD_DIR') }
  feed['regexp'] = ENV['RSS_REGEXP'] unless ENV['RSS_REGEXP'].to_s.empty?
  port = Integer(ENV.fetch('TRANSMISSION_RPC_PORT', '9091'), 10, exception: false)
  abort 'Invalid TRANSMISSION_RPC_PORT' unless port && (1..65535).cover?(port)
  path = ENV.fetch('TRANSMISSION_RPC_URL', '/transmission/')
  abort 'Invalid TRANSMISSION_RPC_URL' unless path.start_with?('/') && !path.match?(/[\s?#]/)
  settings = {
    'feeds' => [feed],
    'server' => { 'host' => 'transmission', 'port' => port, 'rpc_path' => path.delete_suffix('/') + '/rpc' }
  }
  # Older configurations used RPC_ENABLED alongside credentials to request login.
  auth = ENV['TRANSMISSION_RPC_AUTHENTICATION_REQUIRED']
  legacy_login = auth.nil? && ENV['TRANSMISSION_RPC_ENABLED'] == 'true' &&
                 (ENV.key?('TRANSMISSION_RPC_USERNAME') || ENV.key?('TRANSMISSION_RPC_PASSWORD'))
  if legacy_login || %w[true yes on 1].include?(auth.to_s.strip.downcase)
    settings['login'] = {
      'username' => ENV.fetch('TRANSMISSION_RPC_USERNAME'),
      'password' => ENV.fetch('TRANSMISSION_RPC_PASSWORD')
    }
  end

  config = '/run/transmission-rss.conf'
  File.open(config, 'w', 0o600) do |file|
    file.chmod(0o600)
    file.write(YAML.dump(settings))
  end
end

# The gem defaults to debug, which dumps the entire config (including login
# credentials and signed feed URLs). Keep mounted configs and reload support.
require 'transmission-rss'
TransmissionRSS::Config.instance['log']['level'] = :info
ARGV.replace(['-c', config])
load Gem.bin_path('transmission-rss', 'transmission-rss')
