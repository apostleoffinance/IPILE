"use client";
import { useEffect, useMemo, useState } from "react";
import { Download, FileText } from "lucide-react";
import { MoneyAmount } from "@/components/financial/MoneyAmount";
import { ChartShell, moneyAxisFormatter, useAxisStyle, useChartPalette } from "@/components/charts/ChartShell";
import type { EChartsOption } from "echarts";
import { ContentContainer } from "@/components/layouts/ContentContainer";
import { PageHeader } from "@/components/layouts/PageHeader";
import { SectionHeader } from "@/components/layouts/SectionHeader";
import { AppShell } from "@/components/shared/AppShell";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingState } from "@/components/shared/LoadingState";
import { Button } from "@/components/ui/button";
import { Tabs,TabsContent,TabsList,TabsTrigger } from "@/components/ui/tabs";
import { useHouseholdCurrency } from "@/hooks/useHouseholdCurrency";
import { getAnnualReport,getGivingReport,getMonthlyReport,getQuarterlyReport,type Report } from "@/lib/api";

const kinds=["monthly","quarterly","annual","giving"] as const;
type Kind=(typeof kinds)[number];
const now=new Date();
const currentMonth=`${now.getFullYear()}-${String(now.getMonth()+1).padStart(2,"0")}`;
const currentYear=now.getFullYear();
const currentQuarter=Math.floor(now.getMonth()/3)+1;
const moneyKeys=["income","expenses","savings","investments","giving","debt_reduction","surplus","net_worth_change","allocated","actual","limit","vs_limit"];

export default function ReportsPage(){
 const [kind,setKind]=useState<Kind>("monthly");
 const [month,setMonth]=useState(currentMonth);
 const [year,setYear]=useState(currentYear);
 const [quarter,setQuarter]=useState(currentQuarter);
 const [report,setReport]=useState<Report|null>(null);
 const [error,setError]=useState<string|null>(null);
 const [pending,setPending]=useState(true);
 const currency=useHouseholdCurrency();

 useEffect(()=>{
  let active=true;
  setPending(true);setError(null);setReport(null);
  const load=kind==="monthly"?getMonthlyReport(`${month}-01`):kind==="quarterly"?getQuarterlyReport(year,quarter):kind==="annual"?getAnnualReport(year):getGivingReport(year);
  load.then(value=>{if(active)setReport(value)}).catch((err:Error)=>{if(active)setError(err.message)}).finally(()=>{if(active)setPending(false)});
  return()=>{active=false};
 },[kind,month,quarter,year]);

 const periodLabel=useMemo(()=>kind==="monthly"?new Date(`${month}-01T12:00:00`).toLocaleDateString(undefined,{month:"long",year:"numeric"}):kind==="quarterly"?`Q${quarter} ${year}`:String(year),[kind,month,quarter,year]);

 function downloadReport(){
  if(!report)return;
  const rows=[["Field","Value"],...Object.entries(report.payload).map(([key,value])=>[key,typeof value==="object"?JSON.stringify(value):String(value??"")])];
  const csv=rows.map(row=>row.map(value=>`"${value.replaceAll('"','""')}"`).join(",")).join("\n");
  const url=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));
  const anchor=document.createElement("a");anchor.href=url;anchor.download=`ipile-${kind}-report-${report.period_start}.csv`;anchor.click();URL.revokeObjectURL(url);
 }

 return <AppShell><ContentContainer className="ipile-reports-workspace">
  <PageHeader eyebrow="Household intelligence" title="Reports" description="A clear, period-based record of your household's financial activity." actions={<Button type="button" variant="outline" disabled={!report||pending} onClick={downloadReport}><Download className="mr-2 h-4 w-4"/>Export CSV</Button>}/>
  <section className="ipile-report-intro"><div><p className="ipile-insights-label">Financial reporting</p><h2>Make the numbers easier to understand.</h2><p>Choose a reporting period to review recorded figures and export the report for your records.</p></div><div className="ipile-report-intro-icon"><FileText aria-hidden/></div></section>
  <Tabs value={kind} onValueChange={value=>setKind(value as Kind)}>
   <TabsList>{kinds.map(row=><TabsTrigger key={row} value={row} className="capitalize">{row}</TabsTrigger>)}</TabsList>
   <div className="ipile-report-controls">
    {kind==="monthly"?<label>Month<input aria-label="Report month" type="month" value={month} max={currentMonth} onChange={e=>setMonth(e.target.value)}/></label>:null}
    {kind==="quarterly"?<label>Quarter<select aria-label="Report quarter" value={quarter} onChange={e=>setQuarter(Number(e.target.value))}>{[1,2,3,4].map(q=><option key={q} value={q}>Q{q}</option>)}</select></label>:null}
    {kind!=="monthly"?<label>Year<input aria-label="Report year" type="number" min="2000" max={currentYear} value={year} onChange={e=>setYear(Math.min(currentYear,Math.max(2000,Number(e.target.value)||currentYear)))}/></label>:null}
    <div className="ipile-report-period"><span>Selected period</span><strong>{periodLabel}</strong></div>
   </div>
   {kinds.map(row=><TabsContent key={row} value={row}>
    {pending?<LoadingState/>:null}
    {error?<><ErrorState message={error}/><Button type="button" variant="outline" onClick={()=>{setError(null);setPending(true);const load=kind==="monthly"?getMonthlyReport(`${month}-01`):kind==="quarterly"?getQuarterlyReport(year,quarter):kind==="annual"?getAnnualReport(year):getGivingReport(year);load.then(setReport).catch((err:Error)=>setError(err.message)).finally(()=>setPending(false))}}>Try again</Button></>:null}
    {report&&!pending&&kind===row?<ReportBody report={report} currency={currency??"NGN"}/>:null}
   </TabsContent>)}
  </Tabs>
 </ContentContainer></AppShell>;
}

function ReportBody({report,currency}:{report:Report;currency:string}){
 const payload=report.payload;
 const figures=moneyKeys.filter(key=>typeof payload[key]==="string");
 const headlineKeys=["income","expenses","surplus","net_worth_change"].filter(key=>typeof payload[key]==="string");
 return <article className="ipile-report-card">
  <div className="ipile-report-card-heading"><div><p className="ipile-insights-label">{String(payload.title??report.kind)}</p><h2>{String(payload.period_label??report.period_start)}</h2><p>{report.period_start} — {report.period_end}</p></div><span>Household report</span></div>
  {figures.length?<section className="ipile-report-visual-section"><SectionHeader title="Financial overview" description="A visual summary of the money recorded during this reporting period."/>
   {headlineKeys.length?<div className="ipile-report-kpis">{headlineKeys.map(key=><div key={key}><span>{key.replaceAll("_"," ")}</span><strong><MoneyAmount amount={payload[key] as string} currency={currency}/></strong></div>)}</div>:null}
   <ReportCharts payload={payload} currency={currency}/>
   <details className="ipile-report-details"><summary>View all report figures</summary><div className="ipile-report-figures">{figures.map(key=><div key={key}><span>{key.replaceAll("_"," ")}</span><strong><MoneyAmount amount={payload[key] as string} currency={currency}/></strong></div>)}</div></details>
  </section>:<EmptyState title="No financial figures in this report" body="The selected report does not contain summary figures yet."/>}
  {typeof payload.health_score==="string"?<section className="ipile-report-note"><span>Financial health</span><strong>{payload.health_score}/100{typeof payload.health_label==="string"?` · ${payload.health_label}`:""}</strong></section>:null}
  {payload.top_overspend&&typeof payload.top_overspend==="object"?<section className="ipile-report-note"><span>Top overspend</span><strong>{(payload.top_overspend as {category:string}).category} · <MoneyAmount amount={(payload.top_overspend as {amount:string}).amount} currency={currency}/></strong></section>:null}
  {typeof payload.best_improvement==="string"?<section className="ipile-report-note"><span>Best improvement</span><strong>{payload.best_improvement}</strong></section>:null}
  {payload.upcoming_risk&&typeof payload.upcoming_risk==="object"?<section className="ipile-report-note"><span>Upcoming risk</span><strong>{(payload.upcoming_risk as {title:string}).title} · {(payload.upcoming_risk as {date:string}).date}</strong></section>:null}
 </article>;
}

function ReportCharts({payload,currency}:{payload:Record<string,unknown>;currency:string}){
 const palette=useChartPalette(),axis=useAxisStyle();
 const cashKeys=["expenses","savings","investments","giving","debt_reduction"];
 const cashParts=cashKeys.filter(key=>typeof payload[key]==="string"&&Number(payload[key])>0);
 const comparison=["income","expenses"].filter(key=>typeof payload[key]==="string");
 const givingKeys=["allocated","actual","limit"].filter(key=>typeof payload[key]==="string");
 const barKeys=comparison.length>=2?comparison:givingKeys;
 const flowOption=useMemo<EChartsOption|null>(()=>barKeys.length<2?null:{
  color:[palette.accent,palette.warning],
  tooltip:{trigger:"axis",axisPointer:{type:"shadow"},valueFormatter:(value)=>new Intl.NumberFormat(undefined,{maximumFractionDigits:2}).format(Number(value))+" "+currency},
  grid:{left:110,right:25,top:15,bottom:24},
  xAxis:{type:"value",axisLabel:{...axis.axisLabel,formatter:moneyAxisFormatter},splitLine:axis.splitLine,axisLine:axis.axisLine},
  yAxis:{type:"category",data:barKeys.map(key=>key.replaceAll("_"," ").replace(/\\b\\w/g,char=>char.toUpperCase())),axisLabel:axis.axisLabel,axisLine:axis.axisLine,axisTick:{show:false}},
  series:[{type:"bar",barMaxWidth:30,showBackground:true,backgroundStyle:{color:palette.line,opacity:.18,borderRadius:5},itemStyle:{borderRadius:[0,6,6,0]},data:barKeys.map(key=>Number(payload[key]))}]
 },[barKeys.join("|"),payload,axis,palette,currency]);
 const mixOption=useMemo<EChartsOption|null>(()=>!cashParts.length?null:{
  color:[palette.warning,palette.accent,palette.gold,palette.critical,palette.muted],
  tooltip:{trigger:"item",valueFormatter:(value)=>new Intl.NumberFormat(undefined,{maximumFractionDigits:2}).format(Number(value))+" "+currency},
  legend:{bottom:0,left:"center",textStyle:{color:palette.muted},itemWidth:9,itemHeight:9},
  series:[{type:"pie",radius:["48%","72%"],center:["50%","44%"],avoidLabelOverlap:true,label:{show:true,formatter:"{b}",color:palette.muted},labelLine:{length:10,length2:8},data:cashParts.map(key=>({name:key.replaceAll("_"," ").replace(/\\b\\w/g,char=>char.toUpperCase()),value:Number(payload[key])}))}]
 },[cashParts.join("|"),payload,palette,currency]);
 const flowRows=barKeys.map(key=>[key, String(payload[key])]);
 const mixRows=cashParts.map(key=>[key,String(payload[key])]);
 return <div className="ipile-report-charts">
  {flowOption?<section><div className="ipile-report-chart-heading"><h3>{comparison.length>=2?"Income vs expenses":"Giving against your limit"}</h3><p>{comparison.length>=2?"Compare money received with money spent.":"Compare allocated giving, actual giving and the recorded limit."}</p></div><ChartShell option={flowOption} height={245} dataTable={{caption:comparison.length>=2?"Income and expenses comparison":"Giving allocation comparison",columns:["Figure","Amount"],rows:flowRows}}/></section>:null}
  {mixOption?<section><div className="ipile-report-chart-heading"><h3>Where the money went</h3><p>Breakdown of the recorded outflow and allocation categories.</p></div><ChartShell option={mixOption} height={275} dataTable={{caption:"Household money allocation",columns:["Category","Amount"],rows:mixRows}}/></section>:null}
  {!flowOption&&!mixOption?<p className="ipile-report-chart-empty">Charts will appear when this report contains comparable financial figures.</p>:null}
 </div>;
}
