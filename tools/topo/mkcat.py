# Build the app's topos.json from the zone catalogue + the list of maps already on the map server.
import json
cat=json.load(open('/tmp/claude-0/s/786938536169/scratchpad/topo/topos_zone.json'))
ready={l.split()[0] for l in open('/tmp/claude-0/s/786938536169/scratchpad/topo/published.txt') if l.strip()}
out=[{'id':m['id'],'t':m['t'].replace('_',' '),'y':m['y'],'sc':m['sc'],'b':[round(v,4) for v in m['b']],**({'r':1} if m['id'] in ready else {})} for m in cat]
out.sort(key=lambda m:(m['t'],m['y']))
try: out+=[m for m in json.load(open('/home/user/oldground/topos.json'))['maps'] if m.get('k')=='photo']   # NRCan air photos (tools/napl)
except Exception: pass
out.sort(key=lambda m:(m['t'],m['y']))
json.dump({'host':'https://maps.oldground.workers.dev','maps':out},open('/home/user/oldground/topos.json','w'),separators=(',',':'))
print(len(out),'maps,',sum('r' in m for m in out),'ready')
