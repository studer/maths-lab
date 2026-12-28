local plugins={} for name in string.gmatch("index,webfetch,websearch,bash,batch,grep,glob,skill,question,todo_write,read,write,edit,memory,task,code_execution,view_image,list","[^,]+") do plugins[name]={enabled=false} end maki.setup({plugins=plugins})
maki.provider.register({slug="prooflab",display_name="Local Lean",codec="openai",base_url="http://127.0.0.1:1/v1",api_key_env="PROOFLAB_API_KEY",accepts_arbitrary_models=true,models={{prefixes={"lab"},tier="strong",context_window=262144,max_output_tokens=131072}}})
local function register(name, description)
 maki.api.register_tool({name=name,description=description,kind="read",schema={type="object",properties={text={type="string"}},required={"text"}},handler=function(input)
 local res,err=maki.net.request("http://127.0.0.1:1/"..name,{method="POST",headers={authorization="Bearer offline-probe",["content-type"]="application/json"},body=maki.json.encode(input),timeout=120,retry=0})
 if not res then return "Tool failure: "..tostring(err) end
 return res.body
 end})
end
register("lean_check","Submit your entire tactic body after := by to Lean. Returns compiler feedback. Only a verified proof counts.")
register("lean_edit","Edit the most recent submission in this session. One edit per turn. First line REPLACE start end with inclusive line numbers, then replacement lines. Runs Lean.")
register("mathlib","Find imported theorems by exact Lean name (up to six names in one call) or a name fragment. No natural language. Use lean_check to test applicability.")
register("notebook","Read shared progress with empty text or append a compact finding or failed strategy. Shared only within this problem trial.")
maki.pack.add({
 {src="https://github.com/fff7d1bc/maki-checkpoint",version="782519b40163222384ed102509f3f2584d9b974c"},
 {src="https://github.com/lbartoletti/maki-goal",version="ba401b2b12877cb93b5721186b050bb8778ab787"},
 {src="https://github.com/karlprieb/maki-sidebar",version="e0d8e2593dd735be5f680b826c0a8dc36b2e1eb5"},
})
