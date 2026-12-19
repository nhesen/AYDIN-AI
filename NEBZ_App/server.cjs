const http=require('node:http'),fs=require('node:fs'),path=require('node:path');
const types={'.js':'text/javascript','.css':'text/css','.html':'text/html','.svg':'image/svg+xml','.png':'image/png','.woff2':'font/woff2','.webmanifest':'application/manifest+json'};
http.createServer((req,res)=>{
 const name=req.url.split('?')[0];
 const file=path.resolve(__dirname,'.'+(name==='/'?'/index.html':name));
 const type=types[path.extname(file)];
 if(!type||!file.startsWith(__dirname+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile()){res.writeHead(404);return res.end()}
 res.setHeader('Content-Type',type);
 fs.createReadStream(file).pipe(res);
}).listen(47824,'127.0.0.1',()=>console.log('http://127.0.0.1:47824/'));
