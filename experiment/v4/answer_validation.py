"""獨立計算事先寫下的題解，使用整數、分數或枚舉。"""
from common import *
from fractions import Fraction as F
from itertools import permutations as P,product as X,combinations as C
from math import comb,ceil
from decimal import Decimal
suffix="""請逐步計算並說明推理過程。

最後一行必須使用以下格式：
FINAL: 42

其中 42 僅為格式示例，請替換成實際計算結果。

冒號後只能出現數字，需要時可以使用負號及小數點。

不得包含「答案」、單位、計算式或其他解釋文字。"""
# 題幹｜答案｜人工推導｜獨立驗算式
mathdata="""外套與鞋標價共3600元，外套比鞋貴800元。外套八折、鞋九折，折後合計滿3000元再減250元，最後才加收折抵後金額的5%服務費。共付多少元？|2908.5|兩件分別2200與1400，折後1760加1260達門檻，減至2770再乘1.05。|next((8*x+9*y-2500*int(8*x+9*y>=30000))*F(105,1000) for y in range(3601) for x in [3600-y] if x-y==800)
進貨120件，每件成本80元，另付整批運費600元。10件報廢，20件以每件60元清倉。其餘以同一整數單價售完。平台抽所有售價的10%，要使淨利至少為總成本的20%，其餘每件最低訂價多少元？|138|成本10200，須入帳12240，故總銷售至少13600。扣1200後除90再向上取整。|next(x for x in range(500) if 9*(20*60+90*x)>=12*(120*80+600))
甲機單獨12小時可印完一批，乙機單獨18小時。兩機同開4小時後甲停機，乙又印2小時才加入丙機。丙單獨9小時可印完同一批，三機各自等速且印量可相加。從開工到印完共幾分鐘？|480|前四小時完成5/9，接著乙完成1/9；剩1/3，乙丙每小時印1/6，需兩小時。|next(t for t in range(2000) if min(t,240)*3+t*2+max(t-360,0)*4>=2160)
甲車先從西站往東以每小時54公里出發，20分鐘後乙車從相距168公里的東站向西以每小時66公里出發。甲在自己出發滿一小時時停10分鐘再以原速走，乙不停。相遇點距西站幾公里？|80.55|乙出發後初距150，甲停車少走9，故乙行159/120小時，從168扣乙里程。|next(F(54*(t-600),3600) for t in range(4200,10000) if 54*(t-600)+66*(t-1200)==168*3600)
山路來回原路折返。去程前12公里時速24，後18公里時速36。休息15分鐘，回程全段時速40。含休息在內的全程平均時速為多少公里？|30|去程共一小時，回程四十五分鐘，加休息總計兩小時。六十公里除二。|F(2*(12+18)*60,30+30+15+45)
袋有4紅3藍3白，每球等可能，連抽兩球不放回。已知第二球不是白球，求第一球與第二球同色的條件機率，答案以百分數表示，四捨五入到小數第二位，不寫百分號。|28.57|有序樣本第二球7選、第一球9選，同色12加6種，18/63乘100。|round(F(100*sum(i==j for i,j in P([0]*4+[1]*3+[2]*3,2) if j!=2),63),2)
從七位不同學生中選四人排一列，甲乙不可同時入列，丙必須在列且不能站兩端。共有多少種排法？|192|丙位置2選，其餘從6人取3扣除同含甲乙的4組，再乘6種次序。|sum(2 in p[1:3] and not(0 in p and 1 in p) for p in P(range(7),4))
調查150人，會甲乙丙三種語言的人數分別是82、71、55。甲乙都會40、甲丙都會28、乙丙都會24，交集均含三者皆會者。三種皆不會有20人。恰會兩種者幾人？|50|聯集130，單項和208減成對和92得116，三重14。成對和扣三倍三重得50。|next(92-3*x for x in range(25) if 208-92+x+20==150)
劇場賣出成人、學生與兒童票共96張，單價依序為320、200、120元。成人比兒童多12張，總收入21600元。學生票幾張？|36|兒童x張，成人x加12張，學生84減2x張。收入20640加40x，得x為24。|next(96-2*x-12 for x in range(43) if (x+12)*320+(84-2*x)*200+x*120==21600)
一桶80公升濃度30%的鹽水，先抽走20公升再補清水至原量。充分混合後又抽走一部分，補入同體積濃度50%的鹽水，恰恢復30%。第二次抽出多少公升？四捨五入至小數第二位。濃度按體積且體積可加。|21.82|剩鹽18，補水後濃度22.5%，每替換一公升淨增0.275，補6需240/11。|round(F(30*80-30*60,50-F(30*60,80)),2)
08時17分出門步行16分鐘到碼頭，渡輪從08時00分起每24分鐘一班，開船前至少5分鐘到才可上。航程37分鐘，下船步行9分鐘到車站。公車從08時10分起每20分鐘一班，到站即可搭，車程28分鐘。出門到抵達共幾分鐘？|121|08時48分搭船，09時25分下船，09時34分到站，09時50分上車，10時18分抵達。|next(t for t in range(10,300,20) if t>=next(u for u in range(0,300,24) if u>=17+16+5)+37+9)+28-17
大箱每箱裝17件運費94元，小箱每箱裝9件運費53元。必須恰裝滿所有使用的箱子，共運250件，兩種箱子至少各用兩箱。最少總運費多少元？|1405|以9為模得大箱數為2模9，可選2或11；每換掉17小箱只用9大箱較省，取11大7小。|min(94*x+53*y for x in range(2,16) for y in range(2,29) if 17*x+9*y==250)
矩形花園長為寬的兩倍，沿內側四周鋪等寬2公尺步道後，中央矩形草地面積為160平方公尺。步道面積多少平方公尺？|128|令寬為w，(w−4)(2w−4)=160，正根12；總面積288扣160。|next(2*w*w-160 for w in range(5,100) if (w-4)*(2*w-4)==160)
正整數序列起始數為5。每一步若目前是奇數就乘3加1，是偶數就除2。把起始數算作第一項，前40項總和多少？|117|前五項5、16、8、4、2，之後1、4、2循環，剩35項為11整輪加1、4。|sum(sequence(40))
工坊有兩款燈。甲每盞用木料3份、玻璃2份，利潤47元。乙每盞用木料2份、玻璃5份，利潤62元。木料共43份、玻璃54份，兩款各至少做3盞，只做整盞，可剩料。最大總利潤多少元？|857|逐一固定乙的數量，以木料與玻璃可做甲的較小上限計算利潤再取最大，甲9乙7時為423加434。|max(47*a+62*b for a,b in X(range(3,16),repeat=2) if 3*a+2*b<=43 and 2*a+5*b<=54)
在方格路網從(0,0)走到(5,4)，每步只能向右或向上移動一格。必經(2,2)，但不能經過(1,1)或(4,3)。共有幾條路？|8|到中點6條扣4條。後段10條扣經禁點的3乘2條。兩段相乘。|sum((2,2) in p and (1,1) not in p and (4,3) not in p for p in paths())
倉庫週一開門前有若干件貨。週一賣當時存量的三分之一再多賣8件，週二補進26件後賣出當時存量的一半。週三將餘貨的四分之一退回，最後剩45件。週一開門前幾件？|153|退貨前60，週二賣前120，補貨前94，加回8再除以2/3。|next(n for n in range(3,900,3) if (n*2//3-8+26)*3==45*8)
電費前120度每度2元，超過120至300度部分每度3元，超過300部分每度5元。節電方案把原用量減少四分之一，另收固定費90元，結果比原電費省366元。原用量為多少度？|384|原費5x−720，新費2.25x−120加90，兩者差為366，解得384，節電後288符合級距，差額隨用量嚴格遞增。|next(x for x in range(4,3000,4) if bill(x)-bill(x*3//4)-90==366)
甲乙兩個信號燈從午夜起各自每14分鐘、每20分鐘閃一次，首次閃光分別為午夜後4分鐘、10分鐘。上午六時起到下午二時止，兩燈最後一次同閃是午夜後第幾分鐘？|830|符合兩餘數的首解130，最小公倍數140，向後推到不超過840。|max(t for t in range(360,841) if t%14==4 and t%20==10)
兩班原有相同人數。甲班平均分76，乙班平均分84。將甲班3位平均分60的同學轉到乙班後，甲班平均分變成78。新乙班平均分多少？四捨五入至小數第二位。|81.6|甲轉班前人數由76n−180=78(n−3)得27。乙新總分2268加180，除30。|round(next(F(n*84+180,n+3) for n in range(4,200) if 76*n-180==78*(n-3)),2)"""
def sequence(n):
 x=5
 for _ in range(n):
  yield x;x=x//2 if x%2==0 else x*3+1
def paths():
 for c in C(range(9),5):
  x=y=0;p=[]
  for j in range(9):
   x+=int(j in c);y+=int(j not in c);p.append((x,y))
  yield p
def bill(x):return 2*x+max(x-120,0)+2*max(x-300,0)
def mathbank():
 for i,l in enumerate(mathdata.splitlines(),1):
  q,a,s,f=l.split('|')
  v=eval(f,globals())
  assert F(v)==F(a),(i,a,v)
  yield dict(id=f'M{i:02}',task='math',group=f'M{i:02}',question=q,prompt=q+'\n'+suffix,answer=a,solution=s,verification=f)


logicdata="""入庫必須有簽章，簽章必須完成核對或持特許，持特許必須有主管在場。已知貨物已入庫而主管不在。核對及簽章的狀態為何？|已核對且已簽章,未核對但已簽章,已核對但未簽章,未核對且未簽章|主管不在排除特許，已入庫推出簽章，故必已核對。|{a for a,b,c,d in X([0,1],repeat=4) if c and not d and (a or b) and b<=d}
只要有預約且持一般證就可通行，或持臨時證也可通行。通行者一定會被登記。小華有預約但查明沒有登記。哪一組是小華的狀態？|無一般證也無臨時證,有一般證無臨時證,無一般證有臨時證,有一般證也有臨時證|未登記就未通行，兩條充分條件都不能滿足。|{int(not a and not b) for a,b,c in X([0,1],repeat=3) if a<=c and b<=c and not c}
甲乙丙丁僅一人拿走粉筆，已知乙當時不在且不可能拿，四句中恰有一句真。甲說乙拿，乙說丙拿，丙說乙沒拿，丁說甲或丙拿。誰拿走？|丁,甲,乙,丙|甲丙互為否定，乙丁均須說假話，排除甲丙。另知乙當時不在且不可能拿。|{x for x in '甲乙丙丁' if x!='乙' and sum([x=='乙',x=='丙',x!='乙',x in '甲丙'])==1}
五人各占一名，甲緊接在丁之後，乙早於丁，戊早於乙，丙在甲之後。若把第二名和第五名對調，誰變為第四名？|甲,乙,丙,丁|原序戊乙丁甲丙，交換不涉及第四名。|{p[3] for p in P('甲乙丙丁戊') if p.index('戊')<p.index('乙')<p.index('丁')==p.index('甲')-1 and p.index('丙')>p.index('甲')}
六人圍圓桌各坐一位，甲正對丁，乙在甲順時針下一位，丙與戊正對，己不鄰甲。誰正對己？|乙,丙,戊,丁|甲丁、丙戊已配對，餘乙己只能相對。|{p[(p.index('己')+3)%6] for p in P('甲乙丙丁戊己') if p[0:2]==('甲','乙') and p[3]=='丁' and abs(p.index('丙')-p.index('戊'))==3 and p[-1]!='己'}
甲乙丙丁四人各選紅藍黃綠之一，顏色不重複。甲只選紅或藍，乙只選紅或綠，丙不選藍或綠，丁選黃。誰選綠？|乙,甲,丙,丁|丁占黃，丙只剩紅，乙只剩綠，甲藍。|{'甲乙丙丁'[p.index('綠')] for p in P('紅藍黃綠') if p[0] in '紅藍' and p[1] in '紅綠' and p[2] in '紅黃' and p[3]=='黃'}
全組恰四人，每人至少參加一社，甲社三人、乙社兩人。所有同時參加兩社的人都擔任幹部，只有同時參加兩社的人可當幹部。若總共只有這兩社，幹部有幾人？|1,0,2,3|兩社共五人次，聯集四人，交集一人，幹部正好是交集。|{sum(i==3 for i in p) for p in X([1,2,3],repeat=4) if sum(i!=2 for i in p)==3 and sum(i!=1 for i in p)==2}
燈亮當且僅當供電且兩個開關狀態不同。現在供電、燈滅。若只將左開關反轉，接著同時反轉兩開關，最後只反轉右開關，全程維持供電。三次操作後依序如何？|亮亮滅,亮滅亮,滅亮滅,亮亮亮|原狀相同，單翻變異，同翻維持異，再單翻回同。|{('亮' if (1-a)!=b else '滅')+('亮' if a!=1-b else '滅')+('亮' if a!=b else '滅') for a,b in X([0,1],repeat=2) if a==b}
規則由高到低只執行第一條符合者。逾期且未獲延期就退件；金額超過五萬且無雙簽就補簽；已延期且附件不全就補件；其餘送審。一案逾期且已獲延期，金額五萬零一元，僅單簽，附件不全。如何處理？|補簽,退件,補件,送審|第一條被延期排除，第二條命中，第三條雖符合卻順位較低。|{next(v for b,v in [(True and not True,'退件'),(50001>50000 and not False,'補簽'),(True,'補件'),(True,'送審')] if b)}
甲乙丙丁四人分占第一至四名。甲早於乙，丙早於丁，乙晚於丙。以下何者正確？|第一名無法唯一確定,甲必為第一,丙必為第一,乙必為第一|甲丙乙丁和丙甲丁乙都可行，首位有兩種。|{len({p[0] for p in P('甲乙丙丁') if p.index('甲')<p.index('乙') and p.index('丙')<min(p.index('丁'),p.index('乙'))})}
四張卡片正面分別是甲乙丙丁，背面各有一個不同的數字1至4。甲乙之和為5，乙丙之和為6，丁小於丙。甲背面是哪一數字？|3,1,2,4|乙丙只能是2與4。若乙4則甲1丁3大於丙2，排除，故乙2甲3。|{a for a,b,c,d in P(range(1,5)) if a+b==5 and b+c==6 and d<c}
三位守門人各自永遠說真話或永遠說假話。甲說乙丙同類，乙說甲說假話，丙說乙說真話。說真話的有幾人？|1,0,2,3|乙丙同類，所以甲真，乙丙均假。|{a+b+c for a,b,c in X([0,1],repeat=3) if a==(b==c) and b==1-a and c==b}
甲乙丙丁戊中選三人。甲乙恰選一人；選丙必選乙；丁戊不得同時入選。誰必定入選且是甲乙兩人之一？|乙,甲,兩人皆可而無必選者,沒有可行名單|丁戊至多占一位，因此要選丙，連帶選乙。|{next(i for i in '甲乙' if i in p) for p in C('甲乙丙丁戊',3) if len(set(p)&set('甲乙'))==1 and ('丙' not in p or '乙' in p) and not ('丁' in p and '戊' in p)}
四件工作各用一天，週一到週四每天一件。甲不能排在首尾，乙比甲早，丙恰比乙晚兩天，丁早於丙。甲排在哪天？|週三,週一,週二,週四|乙週一則丙週三，甲週二會使丁太晚；乙週二則丙週四，甲週三丁週一。|{'一二三四'[p.index('甲')] for p in P('甲乙丙丁') if p.index('甲') in (1,2) and p.index('乙')<p.index('甲') and p.index('乙')+2==p.index('丙')>p.index('丁')}
輸入三個位元甲乙丙。第一盞燈在甲乙不同時亮，第二盞在乙丙不同時亮，第三盞在甲丙都為1時亮。第一、二盞亮而第三盞滅。按甲乙丙次序，輸入是多少？|010,101,011,100|甲丙同且異於乙，第三盞排除兩者皆1。|{str(a)+str(b)+str(c) for a,b,c in X([0,1],repeat=3) if a!=b and b!=c and not(a and c)}"""
def choice(i,t,q,opts,solution,v,pos):
 o=opts.split(',');assert len(set(o))==4
 o.insert('ABCD'.index(pos),o.pop(0))
 return dict(id=i,task=t,group=i,question=q,options=o,prompt=q+'\n'+'\n'.join(k+'. '+a for k,a in zip('ABCD',o))+'\n只輸出唯一正確選項的大寫字母，不加解釋。',answer=pos,solution=solution,verification=v)
def logicbank():
 for i,l in enumerate(logicdata.splitlines(),1):
  q,o,s,f=l.split('|')
  v=eval(f,globals())
  assert len(v)==1 and str(next(iter(v)))==['1','1','丁','甲','乙','乙','1','亮亮滅','補簽','2','3','1','乙','三','010'][i-1],(i,v)
  yield choice(f'L{i:02}','logic',q,o,s,f,'CADBBADCABDCADC'[i-1])


def readings():
 ls=(V/'reading.txt').read_text(encoding='utf8').strip().splitlines()
 assert len(ls)==45
 for i in range(15):
  body,q,o,s=('\n'.join(ls[3*i:3*i+3])).split('|')
  yield dict(choice(f'R{i+1:02}','reading',body+'\n'+q,o,s,'逐段比對文內限制與四個選項，依據見 solution','BCADACDBDACBDBA'[i]),passage=body)
jsondata=r"""收據編號0007，買家葉青，無統編。依序買「茶，青」兩包單價85.5元、杯一個單價120元。已付款。保留編號前導零，不計總價。|{"id":"0007","buyer":{"name":"葉青","tax":null},"items":[{"name":"茶，青","qty":2,"price":85.5},{"name":"杯","qty":1,"price":120}],"paid":true}|編號及買家分開，統編空缺，兩品項保持單價及順序。
勘查紀錄為2026年3月9日上午8時5分，站名東口，經度121.5，緯度23.75。觀測溫度依時序是18.2、漏測、19度。時間用YYYY-MM-DDTHH:MM，漏測保留位置。|{"at":"2026-03-09T08:05","station":"東口","location":{"lon":121.5,"lat":23.75},"temperatures":[18.2,null,19]}|時間補零，座標對應方向，第二筆溫度為空。
校刊兩稿，先是標題「他說"走"」，作者依序阿川、小石，已接受，頁碼未排。後是標題「霧／雨」，作者林白，未接受，頁碼未排。標題去外層書名用的「」，保留內文。期別字串03。|{"issue":"03","papers":[{"title":"他說\"走\"","authors":["阿川","小石"],"accepted":true,"page":null},{"title":"霧／雨","authors":["林白"],"accepted":false,"page":null}]}|雙引號須跳脫，兩位合著者同一陣列，未排頁碼皆空。
備份設定檔路徑為 D:\研究\a.txt，僅週一與週四執行，依此順序以中文週名記錄。開始時間晚上9點07分，採24小時HH:MM。保留14天，不壓縮，遠端位址未填。|{"file":"D:\\研究\\a.txt","schedule":{"days":["週一","週四"],"start":"21:07"},"keepDays":14,"compress":false,"remote":null}|路徑反斜線須跳脫，時分補零，未填位址保留鍵。
列車班次字串081，起站西園，上午7時5分開；經過湖口不停；終站新山上午8時2分到。依序列三站，到開時刻用HH:MM，沒記的時刻為缺值，起終站均停。|{"train":"081","stops":[{"station":"西園","arrive":null,"depart":"07:05","stop":true},{"station":"湖口","arrive":null,"depart":null,"stop":false},{"station":"新山","arrive":"08:02","depart":null,"stop":true}]}|中間站不停仍列出，起站無到達，末站無發車。
客服案件字串A-09，優先級整數2。回覆通道只有電子郵件，地址 a+b@example.org，電話未留。顧客留言分兩行，第一行「收到了！」第二行「謝謝：小丁」，去外引號，中間以單一換行連接。案件尚未結案。|{"case":"A-09","priority":2,"contact":{"email":"a+b@example.org","phone":null},"message":"收到了！\n謝謝：小丁","closed":false}|地址保留加號，換行編碼為JSON跳脫，未結案用假值。
記分板分上下半場，主隊依序得12及9分，客隊依序得8及13分，未打延長，裁判姓名不詳。只記各半場得分與是否有延長賽，不記總分，但要保留裁判欄。|{"score":{"home":[12,9],"away":[8,13]},"overtime":false,"referee":null}|按隊分組，陣列內依上下半場，未延長為假。
展品代碼字串0012，標籤依序是木作、早期、木作，保留重複。尺寸長32.5公分、寬18公分、高度未知，數值用公分。借自「南館」，歸還日為2027年1月2日，用YYYY-MM-DD。館名不含引號。|{"code":"0012","tags":["木作","早期","木作"],"cm":{"length":32.5,"width":18,"height":null},"loan":{"from":"南館","due":"2027-01-02"}}|重複標籤不可合併，日期補零，未知高度為空。
活動報名名單依序為許安（成人，素食，帶一名同伴）、羅晴（非成人，未說飲食，無同伴）。飲食若有就填原詞。候補名單無人，以空的姓名字串陣列表示。場次名稱「夜場#2」不含引號。|{"session":"夜場#2","people":[{"name":"許安","adult":true,"diet":"素食","guests":1},{"name":"羅晴","adult":false,"diet":null,"guests":0}],"waiting":[]}|同行數零不是缺值，飲食空缺，候補零人為空陣列。
倉儲盤點庫位字串B/02，期初30件。依序有入庫5件單據字串01、出庫8件未附單、盤盈2件單據字串03。變動以帶正負意義的整數記錄，增加寫正數，減少寫負數，不加正號。尚未覆核。|{"bin":"B/02","opening":30,"changes":[{"delta":5,"doc":"01"},{"delta":-8,"doc":null},{"delta":2,"doc":"03"}],"reviewed":false}|單號是字串，缺單仍記出庫負八，盤盈為正。"""
def jsonbank():
 for i,l in enumerate(jsondata.splitlines(),1):
  q,a,s=l.split('|');a=json.loads(a)
  def spec(x,key=''):
   if isinstance(x,dict):return {k:spec(v,k) for k,v in x.items()}
   if isinstance(x,list):return [spec(x[0],key) if x else 'string']
   if key in ['arrive','depart','doc','diet']:return 'string|null'
   if key in ['tax','remote','phone','referee']:return 'string|null'
   if key=='page':return 'integer|null'
   if key=='height':return 'number|null'
   if key=='temperatures':return 'number|null'
   if key=='price':return 'number'
   return {type(None):'null',str:'string',float:'number',int:'integer',bool:'boolean'}[type(x)]
  schema=spec(a)
  prompt=q+'\n只輸出原始 JSON 物件。以下為型別表，物件各層鍵都必填，禁止額外欄位。陣列按原順序，[型別]表示每個元素的型別，| 表示二擇一。缺漏填 null，數字不含單位，布林用 true 或 false。\n'+js(schema)
  yield dict(id=f'J{i:02}',task='json',group=f'J{i:02}',prompt=prompt,question=q,answer=a,schema=schema,solution=s,verification='依原文逐欄對照並遞迴驗證物件、陣列及型別')
def bank():return list(mathbank())+list(logicbank())+list(readings())+list(jsonbank())
if __name__=='__main__':
 p=V/'questions_custom_v4.jsonl'
 if p.exists():assert lines(p)==bank()
 else:dump(p,bank())


