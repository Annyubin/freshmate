import sys, math, warnings; warnings.filterwarnings("ignore")
sys.path.insert(0,'/home/claude/initial_stock_pipeline')
import numpy as np, pandas as pd, initial_stock as m
t=pd.read_pickle('/home/claude/t_series.pkl'); si=pd.read_pickle('/home/claude/si.pkl'); fc=pd.read_pickle('/home/claude/fc.pkl')
t=t[t.series_id.isin(set(si.series_id)) & (t.DAY<=708)].rename(columns={'DAY':'DAY'})
cfg=m.Config(backtest_days=0); CUT=569
sch=m.detect_schema(t,cfg)
d,rep,_=m.clean_and_validate(t,sch,cfg)
open_days,closed=m.build_calendar(d,cfg)
prod=m.assign_shelf_life(d,sch,cfg,si)
series=m.daily_matrix(d,open_days)
ci=int(np.searchsorted(open_days,CUT))
train={k:v[:ci] for k,v in series.items()}; test={k:v[ci:] for k,v in series.items()}
print('train open days',ci,'test open days',len(open_days)-ci,'closed',closed)
def run(cfg_):
    st=m.compute_initial_stock(train,prod,cfg_).merge(prod[['_key','window_days','shelf_life_days']])
    rows=[]
    for k,S,W,SL in zip(st._key,st.initial_stock,st.window_days,st.shelf_life_days):
        o=m.simulate(test[k],float(S),int(W),int(max(1,math.floor(SL)))); o['_key']=k; o['S']=S; rows.append(o)
    return st,pd.DataFrame(rows)
# A: 요구사항 그대로 (평균, k=0)
stA,btA=run(m.Config(safety_k=0.0))
# B/C 비교: 반올림 / 안전재고
_,btB=run(m.Config(safety_k=0.0,rounding='round'))
_,btC=run(m.Config(safety_k=0.5))
# D: 예측 기반 S = origin 568 의 h=1..W 예측합
f=fc[(fc.origin_day==568)].sort_values(['series_id','h'])
Wm=dict(zip(prod._key,prod.window_days))
fS={}
for sid,g in f.groupby('series_id'):
    W=int(Wm[sid]); fS[sid]=math.ceil(g.forecast.iloc[:W].sum()-1e-9)
rowsD=[]
for k in series:
    W=int(Wm[k]); SL=int(max(1,math.floor(prod.set_index('_key').shelf_life_days[k])))
    o=m.simulate(test[k],float(fS.get(k,0)),W,SL); o['_key']=k; o['S']=fS.get(k,0); rowsD.append(o)
btD=pd.DataFrame(rowsD)
def tot(b): 
    s=b[['bt_demand','bt_sold','bt_waste','bt_received']].sum(); return s.bt_sold/s.bt_demand, s.bt_waste/s.bt_received
summ=pd.DataFrame([(n,)+tot(b) for n,b in [('A 평균 올림(요구사항)',btA),('B 평균 반올림',btB),('C 평균+0.5σ',btC),('D 예측합(참고)',btD)]],columns=['방식','충족률','폐기율'])
print(summ.to_string(index=False))
# 결과 시트
res=prod.merge(stA[['_key','history_days','n_blocks','avg_daily_demand','block_sum_mean','initial_stock']],on='_key')
res=res.merge(btA[['_key','bt_demand','bt_sold','bt_waste','bt_fill_rate','bt_waste_rate']],on='_key')
res=res.merge(pd.Series(fS,name='S_forecast_ref').rename_axis('_key').reset_index(),on='_key',how='left')
res=res.rename(columns={'_key':'series_id'})
res['reorder_cycle_days']=res.window_days; res['next_reorder_day']=CUT+res.window_days
byW=btA.merge(prod[['_key','window_days']]).groupby('window_days')[['bt_demand','bt_sold','bt_waste','bt_received']].sum()
byW['충족률']=byW.bt_sold/byW.bt_demand; byW['폐기율']=byW.bt_waste/byW.bt_received
byW['제품수']=prod.groupby('window_days').size()
print(byW)
rep=pd.DataFrame(rep+[{'check':'actual_vs_trans_match','value':'115,021행 100% 일치','note':'zip actual = 엑셀 거래 합계'},
  {'check':'train_period','value':f'DAY {open_days[0]}~{CUT-1}','note':'초기재고 계산 이력'},
  {'check':'test_period','value':f'DAY {CUT}~708 (영업일 {len(open_days)-ci})','note':'zip actual로 검증'}])
with pd.ExcelWriter('/mnt/user-data/outputs/result_combined.xlsx') as xw:
    res.sort_values('initial_stock',ascending=False).to_excel(xw,sheet_name='initial_stock',index=False)
    summ.to_excel(xw,sheet_name='compare_methods',index=False)
    byW.reset_index().to_excel(xw,sheet_name='backtest_by_window',index=False)
    rep.to_excel(xw,sheet_name='validation',index=False)
print(res.sort_values('initial_stock',ascending=False).head(5)[['series_id','shelf_life_days','window_days','avg_daily_demand','initial_stock','S_forecast_ref','bt_fill_rate','bt_waste_rate']].to_string(index=False))
