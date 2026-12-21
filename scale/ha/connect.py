"""Fail over only before the request body is sent. Limit to lab headless Services."""
import http.client, random, socket, json

def routed(send):
    def call(url,data,timeout=15,headers=None):
        peers={'http://api:9090':('api-peers',9090),'http://model:9091':('model-peers',9091)}
        root='/'.join(url.split('/')[:3])
        if root not in peers:
            return send(url,data,timeout,headers)
        host,port=peers[root]
        nodes=list({entry[4][0] for entry in socket.getaddrinfo(host,port,socket.AF_INET,socket.SOCK_STREAM)})
        random.shuffle(nodes)
        for ip in nodes:
            c=http.client.HTTPConnection(ip,port,timeout=.32)
            try:c.connect()
            except OSError:
                c.close()
                continue
            try:
                c.sock.settimeout(timeout)
                c.request('POST',url[len(root):],json.dumps(data).encode(),{'Content-Type':'application/json',**(headers or {})})
                res=c.getresponse()
                if res.status!=200:raise OSError('lab HTTP '+str(res.status))
                return json.load(res)
            finally:c.close()
        raise ConnectionError('No reachable endpoint')
    return call
