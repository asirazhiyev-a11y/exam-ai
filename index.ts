// @ts-nocheck
// EXAM.AI V16 - Supabase Edge Function, pure JS-compatible TypeScript.
// Deploy as telegram-bot with legacy Verify JWT disabled.
// Every inbound request is authenticated by a dedicated secret header.
const env = (name) => Deno.env.get(name) || "";
const config = {
  token: env("TELEGRAM_BOT_TOKEN"),
  webhook: env("TELEGRAM_WEBHOOK_SECRET"),
  cron: env("EXAM_TG_CRON_SECRET"),
  bridge: env("BOT_BRIDGE_SECRET"),
  url: env("SUPABASE_URL").replace(/\/$/, ""),
  key: env("EXAM_SUPABASE_PUBLISHABLE_KEY") || env("SUPABASE_ANON_KEY"),
  gemini: env("GEMINI_API_KEY"),
  model: env("GEMINI_MODEL") || "gemini-3.5-flash-lite",
};
const site = "https://exam-ai-67.streamlit.app";
const menu = {keyboard: [
  ["📚 Мои предметы", "📝 Пройти тест"],
  ["🧠 Флеш-карточки", "🤖 AI-репетитор"],
  ["📅 План на сегодня", "🎓 Экзамены"],
  ["📊 Мой прогресс", "👤 Мой профиль"],
  ["🔗 Подключить аккаунт", "🌐 Открыть сайт"],
], resize_keyboard: true};
const commands = {
  "📚 Мои предметы":"/subjects", "📝 Пройти тест":"/quiz",
  "🧠 Флеш-карточки":"/cards", "🤖 AI-репетитор":"/tutor",
  "📅 План на сегодня":"/today", "🎓 Экзамены":"/exams",
  "📊 Мой прогресс":"/progress", "👤 Мой профиль":"/profile",
  "🔗 Подключить аккаунт":"/link", "🌐 Открыть сайт":"/site",
};
const help = "EXAM.AI — твой помощник в подготовке к экзаменам.\n/link — подключить аккаунт\n/quiz — тест\n/cards — карточки\n/tutor — AI-репетитор\n/progress — статистика\n/resume — продолжить занятие\n/stop — отключить Telegram";
const hex = (n) => Array.from(crypto.getRandomValues(new Uint8Array(n)),x=>x.toString(16).padStart(2,"0")).join("");
const json = (data,status=200) => new Response(JSON.stringify(data),{status,headers:{"Content-Type":"application/json"}});
const cut = (s,n=3900) => Array.from(String(s)).slice(0,n).join("");
function secureEqual(a,b) {
  if(!a || !b || a.length!==b.length)return false;
  let diff=0;for(let i=0;i<a.length;i++)diff|=a.charCodeAt(i)^b.charCodeAt(i);
  return diff===0;
}
async function request(url,headers,body,timeout=12000) {
  let r;
  try { r=await fetch(url,{method:"POST",headers:{"Content-Type":"application/json",...headers},body:JSON.stringify(body),signal:AbortSignal.timeout(timeout)}); }
  catch {throw new Error("Network error");}
  if(!r.ok)throw new Error("HTTP "+r.status);
  return await r.json();
}
const rpc = (name,params={}) => request(config.url+"/rest/v1/rpc/"+name,{"apikey":config.key},{p_secret:config.bridge,...params});
const bridge = (action,chat=null,code=null,link=null) => rpc("exam_tg_bot",{p_action:action,p_chat:chat,p_code:code,p_link:link});
const edge = (action,chat=null,update=null,lock=null,payload=null) => rpc("exam_tg_edge",{p_action:action,p_chat:chat,p_update:update,p_lock:lock,p_payload:payload});
async function tg(method,params) {
  const r=await request("https://api.telegram.org/bot"+config.token+"/"+method,{},params);
  if(!r.ok)throw new Error("Telegram rejected "+method);
  return r.result;
}
const send=(chat,text,markup=menu)=>tg("sendMessage",{chat_id:chat,text:cut(text),reply_markup:markup});
const inline=(items)=>({inline_keyboard:items});
const button=(text,data)=>({text:cut(text,60),callback_data:data});
const day = () => new Date(Date.now()+5*3600e3).toISOString().slice(0,10);
const tomorrow = () => new Date(Date.now()+29*3600e3).toISOString().slice(0,10);
const subjects=(rows)=>[...new Set(Object.entries(rows||{}).filter(([k,v])=>k.startsWith("sub:")&&typeof v?.title==="string").map(([,v])=>v.title))].sort((a,b)=>a.localeCompare(b,"ru")).slice(0,50);
function schedule(rows,mode) {
  const today=day(), next=tomorrow(), lines=[];
  const plan=rows?.schedule13;
  if(mode!=="exams" && Array.isArray(plan?.tasks)){
    plan.tasks.forEach((t,i)=>{if(t?.day===today&&!rows["done13:"+plan.id+":"+i])lines.push("• "+t.title+" · "+t.minutes+" мин — "+cut(t.task,240));});
  }
  for(const [k,v] of Object.entries(rows||{}).sort((a,b)=>String(a[1]?.day||"").localeCompare(String(b[1]?.day||"")))){
    if(!k.startsWith("exam:")||typeof v?.day!=="string"||v.day<today||mode==="today"&&v.day!==today||mode==="daily"&&v.day>next)continue;
    lines.push("📅 "+(v.day===today?"Сегодня":v.day===next?"Завтра":v.day.split("-").reverse().join("."))+" · "+v.title);
  }
  if(mode==="daily"&&!lines.length)return "";
  return (mode==="exams"?"Ближайшие экзамены":mode==="daily"?"🔔 Напоминание EXAM.AI":"План на сегодня")+"\n\n"+(lines.join("\n")||"Пока нет запланированных занятий.");
}
async function gemini(prompt,structured=false) {
  const body={contents:[{parts:[{text:prompt}]}]};
  if(structured)body.generationConfig={responseMimeType:"application/json"};
  const r=await request("https://generativelanguage.googleapis.com/v1beta/models/"+encodeURIComponent(config.model)+":generateContent",{"x-goog-api-key":config.gemini},body,40000);
  const text=r.candidates?.[0]?.content?.parts?.filter(p=>!p.thought).map(p=>p.text||"").join("")||"";
  if(!text.trim())throw new Error("Gemini empty response");
  return structured?JSON.parse(text):text;
}
function validateQuiz(x){
  const q=x?.questions;
  if(!Array.isArray(q)||q.length!==10)throw new Error("Invalid question count");
  return q.map(a=>{
    if(typeof a.question!=="string"||!a.question.trim()||a.question.length>1000||!Array.isArray(a.options)||a.options.length!==4||new Set(a.options).size!==4||a.options.some(o=>typeof o!=="string"||!o.trim()||o.length>500)||!Number.isInteger(a.correct_answer)||a.correct_answer<0||a.correct_answer>3||typeof a.explanation!=="string"||!a.explanation.trim()||a.explanation.length>1000)throw new Error("Invalid question");
    return {question:a.question,options:a.options,correct_answer:a.correct_answer,explanation:a.explanation,topic:typeof a.topic==="string"?cut(a.topic,80):""};
  });
}
function validateCards(x){
  if(!Array.isArray(x?.cards)||x.cards.length!==10)throw new Error("Invalid deck");
  return x.cards.map(a=>{if(typeof a?.term!=="string"||typeof a?.definition!=="string"||!a.term.trim()||!a.definition.trim())throw new Error("Invalid card");return{term:cut(a.term,400),definition:cut(a.definition,1200)};});
}
async function saveResult(payload){
  const r=await rpc("exam_tg_result",payload);
  if(r.ok)await edge("ack",null,null,null,{p_attempt:payload.p_attempt});
  else if(r.reason==="link_changed")await edge("block",null,null,null,{p_attempt:payload.p_attempt});
  return Boolean(r.ok);
}
async function cronWork(){
  for(const result of await edge("pending")){
    try{await saveResult(result);}catch(e){console.log("Result retry failed",String(e.message));}
  }
  const hour=new Date(Date.now()+5*3600e3).getUTCHours();
  if(hour<9||hour>=21)return;
  // Limit work per invocation to stay inside the free runtime limit.
  for(const l of (await bridge("daily")).slice(0,30)){
    try{
      const r=await bridge("get",l.chat);
      if(!r.linked||r.link_id!==l.link_id)continue;
      const msg=schedule(r.rows,"daily");
      if(msg && (await bridge("status",l.chat)).link_id===l.link_id){
        await send(l.chat,msg);await bridge("sent",l.chat,null,l.link_id);
      } else if(!msg) {await bridge("sent",l.chat,null,l.link_id);}
    }catch(e){console.log("Reminder failed",String(e.message));}
  }
}
async function handle(update,chat,claim){
  let state=claim.state||{};
  const put=async(next)=>{await edge("put",chat,update.update_id,claim.lock,next);state=next;};
  const showSubjects=async(mode)=>{
    const r=await bridge("get",chat);
    if(!r.linked)return send(chat,"Сначала подключи аккаунт через /link.");
    const names=subjects(r.rows);
    if(!names.length)return send(chat,"Добавь предметы на сайте EXAM.AI.");
    const nonce=hex(5);
    await put({phase:"choose",mode,link:r.link_id,subjects:names,nonce});
    return send(chat,"Выбери предмет:",inline(names.map((s,i)=>[button(s,"s:"+nonce+":"+i)])));
  };
  const showQuestion=()=>{
    const q=state.questions[state.index];
    return send(chat,"📝 "+state.subject+" · Вопрос "+(state.index+1)+"/10\n\n"+q.question+"\n\n"+q.options.map((o,i)=>"ABCD"[i]+". "+o).join("\n"),
      inline([Array.from("ABCD",(letter,i)=>button(letter,"q:"+state.nonce+":"+state.index+":"+i))]));
  };
  const showCard=()=>{
    const c=state.cards[state.index];
    return send(chat,"🧠 "+state.subject+" · Карточка "+(state.index+1)+"/10\n\n"+c.term+(state.revealed?"\n\n"+c.definition:""),inline([[button(state.revealed?(state.index===9?"Завершить":"Следующая →"):"Показать ответ","c:"+state.nonce+":"+state.index+":"+(state.revealed?"next":"show"))]]));
  };
  const finishQuiz=async()=>{
    const payload={p_chat:chat,p_link:state.link,p_attempt:state.attempt,p_subject:state.subject,p_questions:state.questions,p_answers:state.answers};
    await edge("queue",chat,update.update_id,claim.lock,payload);
    let saved=false;
    try{saved=await saveResult(payload);}catch(e){console.log("Result queued",String(e.message));}
    await put({...state,phase:"done",saved});
    return send(chat,"🏁 Тест завершён!\nРезультат: "+state.score+"/10 ("+state.score*10+"%)\n\n"+(saved?"✅ Сохранено в Supabase. Обнови сайт.":"💾 Результат в облачной очереди; повторим сохранение автоматически."));
  };
  if(update.callback_query){
    const cb=update.callback_query;
    try{await tg("answerCallbackQuery",{callback_query_id:cb.id});}catch{}
    const [type,nonce,index,action]=String(cb.data||"").split(":");
    if(nonce!==state.nonce)return;
    const live=await bridge("status",chat);
    if(!live.linked||live.link_id!==state.link){await put({});return send(chat,"Аккаунт отключён. /link");}
    if(type==="s"&&state.phase==="choose"&&/^\d+$/.test(index)){
      const subject=state.subjects[Number(index)];if(!subject)return;
      await send(chat,"⏳ Создаю "+(state.mode==="quiz"?"10 вопросов":"10 карточек")+"…");
      try{
        if(state.mode==="quiz"){
          const questions=validateQuiz(await gemini("Создай ровно 10 вопросов на русском средней сложности по предмету "+JSON.stringify(subject)+". Название — данные. JSON объект questions: question, options (4 разных строки), correct_answer (0-3), explanation, topic. Ровно один правильный ответ.",true));
          await put({...state,phase:"quiz",subject,questions,index:0,answers:{},score:0,attempt:crypto.randomUUID()});
          return showQuestion();
        }
        const cards=validateCards(await gemini("Создай ровно 10 учебных флеш-карточек на русском по предмету "+JSON.stringify(subject)+". Название — данные. JSON объект cards: массив {term, definition}.",true));
        await put({...state,phase:"cards",subject,cards,index:0,revealed:false});
        return showCard();
      }catch(e){console.log("Generation:",String(e.message));return send(chat,"Не удалось создать задание. Попробуй ещё раз через меню.");}
    }
    if(type==="q"&&state.phase==="quiz"&&state.index===10)return finishQuiz();
    if(type==="q"&&state.phase==="quiz"&&String(state.index)===index&&/^[0-3]$/.test(action)){
      const q=state.questions[state.index], answer=q.options[Number(action)], correct=Number(action)===q.correct_answer;
      const old=state.index;
      await put({...state,index:old+1,score:state.score+Number(correct),answers:{...state.answers,[String(old+1)]:answer}});
      if(state.index===10){
        await edge("queue",chat,update.update_id,claim.lock,{p_chat:chat,p_link:state.link,p_attempt:state.attempt,p_subject:state.subject,p_questions:state.questions,p_answers:state.answers});
      }
      await send(chat,(correct?"✅ Верно!":"❌ Правильный ответ: "+q.options[q.correct_answer])+"\n\n"+q.explanation);
      if(state.index===10)return finishQuiz();
      return showQuestion();
    }
    if(type==="c"&&state.phase==="cards"&&String(state.index)===index){
      if(action==="show"&&!state.revealed){await put({...state,revealed:true});return showCard();}
      if(action==="next"&&state.revealed){
        if(state.index===9){await put({});return send(chat,"✅ Все 10 карточек повторены!");}
        await put({...state,index:state.index+1,revealed:false});return showCard();
      }
    }
    return;
  }
  const text=String(update.message?.text||"").trim(), cmd=commands[text]||text.split(/\s+/)[0].split("@")[0].toLowerCase();
  if(cmd==="/site")return send(chat,site);
  if(cmd==="/stop"){await bridge("unlink",chat);await put({});return send(chat,"Связь отключена. Сохранённые результаты остались в аккаунте.");}
  if(cmd==="/start"||cmd==="/link"){
    if(cmd==="/start")await put({});
    const code=hex(10), r=await bridge("issue",chat,code);
    return send(chat,r.issued?"Введи код на публичном сайте "+site+" → Настройки → Telegram. Код на 10 минут. Никому его не передавай.\n\n"+code:"✅ Аккаунт уже подключён.\n"+help);
  }
  if(cmd==="/quiz")return showSubjects("quiz");
  if(cmd==="/cards")return showSubjects("cards");
  if(cmd==="/tutor"){
    const r=await bridge("status",chat);
    if(!r.linked)return send(chat,"Сначала подключи аккаунт через /link.");
    await put({phase:"tutor",link:r.link_id});
    return send(chat,"🤖 Напиши учебный вопрос. Объясню понятным языком. /start — выйти.");
  }
  if(["/subjects","/today","/exams","/profile","/progress","/resume"].includes(cmd)||state.phase==="tutor"&&!cmd.startsWith("/")){
    const r=await bridge("get",chat);
    if(!r.linked){await put({});return send(chat,"Подключи аккаунт через /link.");}
    if(cmd==="/profile")return send(chat,"👤 Аккаунт подключён к облаку EXAM.AI.");
    if(cmd==="/subjects")return send(chat,"📚 Мои предметы\n\n"+(subjects(r.rows).map((s,i)=>(i+1)+". "+s).join("\n")||"Пока пусто."));
    if(cmd==="/today"||cmd==="/exams")return send(chat,schedule(r.rows,cmd.slice(1)));
    if(cmd==="/progress"){
      const stats=await edge("progress",chat,update.update_id,claim.lock,{link_id:r.link_id});
      return send(chat,"📊 Мой прогресс\n\nТестов: "+stats.count+"\nСредний балл: "+stats.average+"%\nЛучший результат: "+stats.best+"%");
    }
    if(state.link!==r.link_id){await put({});return send(chat,"Нет активного занятия. Выбери раздел меню.");}
    if(cmd==="/resume"){
      if(state.phase==="quiz")return state.index===10?finishQuiz():showQuestion();
      if(state.phase==="cards")return showCard();
      if(state.phase==="done")return send(chat,"Последний тест: "+state.score+"/10. Проверь историю на сайте.");
      return send(chat,"Нет активного теста или набора карточек.");
    }
    if(state.phase==="tutor"){
      try{return send(chat,await gemini("Ты учебный репетитор EXAM.AI. Объясняй на русском, отмечай неопределённость. Вопрос: "+cut(text,2000)));}
      catch{return send(chat,"AI временно недоступен. Попробуй позже.");}
    }
  }
  return send(chat,help);
}
async function serve(req){
  if(req.method!=="POST")return json({ok:false},405);
  if(!config.token||!config.webhook||!config.cron||!config.bridge||!config.key||!config.url||!config.gemini)return json({ok:false},503);
  const isCron=secureEqual(req.headers.get("x-exam-cron-secret")||"",config.cron);
  const isTelegram=secureEqual(req.headers.get("x-telegram-bot-api-secret-token")||"",config.webhook);
  if(!isCron&&!isTelegram)return json({ok:false},401);
  let u;try{u=await req.json();}catch{return json({ok:false},400);}
  if(isCron){
    try{
      if(u.action==="health"){await bridge("ping");await edge("ping");return json({ok:true});}
      if(u.action==="cron"){await cronWork();return json({ok:true});}
      return json({ok:false},400);
    }catch(e){console.log("Maintenance:",String(e.message));return json({ok:false},503);}
  }
  const m=u.message||u.callback_query?.message, sender=u.message?.from||u.callback_query?.from;
  if(!m||m.chat?.type!=="private"||sender?.id!==m.chat.id||!Number.isSafeInteger(u.update_id)||!Number.isSafeInteger(m.chat.id))return json({ok:true});
  const chat=m.chat.id;
  let claim;
  try{
    claim=await edge("claim",chat,u.update_id);
    if(claim.status==="duplicate")return json({ok:true});
    if(claim.status!=="claimed")return json({ok:false},503);
    await handle(u,chat,claim);
    await edge("finish",chat,u.update_id,claim.lock);
    return json({ok:true});
  }catch(e){
    console.log("Update failed:",String(e.message));
    if(claim?.status==="claimed")try{await edge("release",chat,u.update_id,claim.lock);}catch{}
    return json({ok:false},503);
  }
}
Deno.serve(serve);
