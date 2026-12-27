require 'yaml'

config = '/etc/transmission-rss.conf'
unless File.file?(config)
  url = ENV['RSS_URL'].to_s
  abort 'Mount /etc/transmission-rss.conf or set RSS_URL' if url.empty? || url == '**None**'

  feed = { 'url' => url, 'download_path' => ENV.fetch('TRANSMISSION_DOWNLOAD_DIR') }
  feed['regexp'] = ENV['RSS_REGEXP'] unless ENV['RSS_REGEXP'].to_s.empty?
  settings = {
    'feeds' => [feed],
    'server' => { 'host' => 'transmission', 'port' => 9091, 'rpc_path' => '/transmission/rpc' }
  }
  if ENV['TRANSMISSION_RPC_ENABLED'] == 'true' || ENV['TRANSMISSION_RPC_AUTHENTICATION_REQUIRED'] == 'true'
    settings['login'] = {
      'username' => ENV.fetch('TRANSMISSION_RPC_USERNAME'),
      'password' => ENV.fetch('TRANSMISSION_RPC_PASSWORD')
    }
  end

  config = '/run/transmission-rss.conf'
  File.open(config, 'w', 0o600) { |file| file.write(YAML.dump(settings)) }
end

# The gem defaults to debug, which dumps the entire config (including login
# credentials and signed feed URLs). Keep mounted configs and reload support.
require 'transmission-rss'
TransmissionRSS::Config.instance['log']['level'] = :info
ARGV.replace(['-c', config])
load Gem.bin_path('transmission-rss', 'transmission-rss')
