-- Optional, bounded maintenance for the isolated streams lab. No pending message can be removed.
-- KEYS[1] stream; ARGV[1] group; ARGV[2] minimum idle milliseconds; ARGV[3] deletion cap.
local idle=tonumber(ARGV[2])
local cap=tonumber(ARGV[3])
if not idle or idle<=0 or not cap or cap<1 or cap>100 then return redis.error_reply('invalid bound') end
local removed=0
for _,row in ipairs(redis.call('XINFO','CONSUMERS',KEYS[1],ARGV[1])) do
  local item={}
  for n=1,#row,2 do item[row[n]]=row[n+1] end
  if item.pending==0 and item.idle>=idle and removed<cap then
    redis.call('XGROUP','DELCONSUMER',KEYS[1],ARGV[1],item.name)
    removed=removed+1
  end
end
return removed
