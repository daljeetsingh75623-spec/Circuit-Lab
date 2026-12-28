// Local static file server. No install or remote services needed.
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const root = path.join(__dirname, 'public');
const port = Number(process.env.PORT || 5176);
const types = {'.html':'text/html', '.js':'text/javascript', '.css':'text/css'};
const files = new Map(fs.readdirSync(root).map(name => ['/' + name, name]));
files.set('/', 'index.html');
const server = http.createServer((req, res) => {
  const file = files.get(req.url.split('?')[0]);
  if (!file || !types[path.extname(file)]) {
    res.writeHead(404);
    return res.end('File not found');
  }
  fs.readFile(path.join(root, file), (err, data) => {
    if (err) { res.writeHead(500); return res.end('Cannot load file'); }
    res.writeHead(200, {
      'Content-Type': types[path.extname(file)] + '; charset=utf-8',
      'Cache-Control': 'no-store'
    });
    res.end(data);
  });
});
server.on('error', err => {
  console.error(err.code === 'EADDRINUSE' ?
    'Port already in use. Set PORT to another number and start again.' : err.message);
  process.exitCode = 1;
});
server.listen(port, '127.0.0.1', () => {
  const url = 'http://127.0.0.1:' + server.address().port + '/';
  console.log('Circuit Lab is running at ' + url + '  Press Ctrl+C to stop.');
  if (process.platform === 'win32' && process.argv.includes('--open')) {
    require('node:child_process').execFile('explorer.exe', [url], () => {});
  }
});
