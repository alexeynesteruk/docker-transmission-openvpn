# A loopback feed and RPC endpoint for the isolated RSS container.
require 'base64'
require 'json'
require 'socket'
require 'timeout'

feed = <<~XML
  <rss version="2.0"><channel><title>Test</title>
    <item><title>Skip</title><link>https://example.invalid/skip</link></item>
    <item><title>Match</title><link>https://example.invalid/match</link></item>
  </channel></rss>
XML

server = TCPServer.new('127.0.0.1', 9191)
pid = spawn('ruby', '/etc/transmission-rss/start.rb')
begin
  Timeout.timeout(15) do
    ['GET /feed', 'GET /custom/rpc', 'POST /custom/rpc'].each do |expected|
      socket = server.accept
      request = socket.gets.split.first(2).join(' ')
      abort "Expected #{expected}, received #{request}" unless request == expected
      headers = {}
      until (line = socket.gets.chomp).empty?
        key, value = line.split(': ', 2)
        headers[key.downcase] = value
      end
      unless request == 'GET /feed'
        abort 'Missing RPC login' unless headers['authorization'] == 'Basic ' + Base64.strict_encode64('test:secret')
      end
      case request
      when 'GET /feed'
        socket.write("HTTP/1.1 200 OK\r\nContent-Type: application/rss+xml\r\nConnection: close\r\n\r\n", feed)
      when 'GET /custom/rpc'
        socket.write("HTTP/1.1 409 Conflict\r\nX-Transmission-Session-Id: test-session\r\nContent-Length: 0\r\n\r\n")
      else
        abort 'Missing session ID' unless headers['x-transmission-session-id'] == 'test-session'
        body = JSON.parse(socket.read(Integer(headers.fetch('content-length'))))
        abort unless body['method'] == 'torrent-add'
        abort unless body['arguments']['filename'] == 'https://example.invalid/match'
        abort unless body['arguments']['download-dir'] == ENV.fetch('TRANSMISSION_DOWNLOAD_DIR')
        socket.write("HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n", '{"result":"success","arguments":{}}')
      end
      socket.close
    end
  end
ensure
  Process.kill('TERM', pid)
  Process.wait(pid)
end
