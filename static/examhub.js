/* Shared presentation and interaction logic for the role workspaces. */
const calendarKey = day => [day.getFullYear(), String(day.getMonth()+1).padStart(2,'0'), String(day.getDate()).padStart(2,'0')].join('-');
const wizardGroups = [
 ['name','course_id','type','description'], ['duration','max_marks','instructions'],
 ['slot_start','slot_end','booking_start','booking_end','exam_start','exam_end'], ['examiner_ids'], [], []
];
const ChartPanel = {
 props:['series','role'],
 template:`<div class="series-display">
   <div v-if="!series.values.length" class="chart-empty">No records in this view.</div>
   <div v-else-if="series.values.length===1" class="single-series">
     <div class="single-series-score">{{format(series.values[0])}}</div>
     <span>{{series.labels[0]}}</span>
     <progress v-if="isPercent" max="100" :value="series.values[0]" :aria-label="series.labels[0]"></progress>
   </div>
   <div v-else class="plot-frame"><canvas ref="canvas" role="img" :aria-label="summary"></canvas></div>
   <span v-if="series.values.length>1" class="visually-hidden">{{summary}}</span>
 </div>`,
 computed:{
  isPercent(){return this.series.unit==='Percent'},
  summary(){return this.series.labels.map((label,i)=>label+': '+this.format(this.series.values[i])).join(', ')}
 },
 mounted(){this.draw()}, beforeUnmount(){this.chart?.destroy()},
 watch:{summary(){this.$nextTick(this.draw)}},
 methods:{
  format(value){return this.isPercent?value+'%':String(value)},
  draw(){
   if(!this.$refs.canvas){this.chart?.destroy();this.chart=null;return}
   const data={labels:this.series.labels,datasets:[{label:this.series.unit,data:this.series.values,
    backgroundColor:{admin:'#9f3653',examiner:'#625ac3',student:'#157f73'}[this.role],
    maxBarThickness:36,borderRadius:5}]};
   if(this.chart){this.chart.data=data;this.chart.update('none');return}
   this.chart=Vue.markRaw(new Chart(this.$refs.canvas,{type:'bar',data,options:{
    responsive:true,maintainAspectRatio:false,animation:false,plugins:{legend:{display:false}},
    scales:{y:{beginAtZero:true,max:this.isPercent?100:undefined,ticks:{precision:this.isPercent?1:0},grid:{color:'#e8ebf0'}},
     x:{grid:{display:false},ticks:{maxTicksLimit:6,maxRotation:25,callback:function(value){const s=this.getLabelForValue(value);return s.length>18?s.slice(0,17)+'…':s}}}}
   }}));
  }
 }
};
const StatusBadge={props:['status'],template:'<span class="status" :class="tone">{{status}}</span>',computed:{tone(){return ({Completed:'green',Active:'green',Available:'green','Booking Open':'blue',Booked:'blue',Full:'amber','Slot Creation':'amber',Draft:'gray',Cancelled:'red',Failed:'red'})[this.status]||'gray'}}};
const ExamHub = {
 components:{ExamChart:ChartPanel,StatusBadge},
 data(){return {agendaView:'', resultView:'Courses', showPassword:false,sidebarCollapsed:false,scheduleMode:'List',calendarAnchor:'',globalQuery:'',wizardLabels:['Basics','Assessment','Timeline','Examiners','Rubric','Review'],typeFilter:'',courseFilter:'',availableOnly:false,dateFilter:'',sortOrder:'name',examTab:'Overview',examHistory:[],reportFrom:'',reportTo:'',reportExam:'',reportCourse:'',personFilters:{department:'',program:'',academic_year:''},scheduleExaminer:'',scheduleDate:'',scheduleState:'',tablePage:1,tableSize:10}},
 mounted(){this.keyHandler=event=>{
   if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='k'&&this.user){event.preventDefault();this.openSearch()}
   if(event.key==='Escape'){this.closeModal();this.mobileNav=false}
   if(event.key==='Tab'&&this.modal){const nodes=[...document.querySelectorAll('[role=dialog] button:not([disabled]),[role=dialog] input:not([disabled]),[role=dialog] select:not([disabled]),[role=dialog] textarea:not([disabled]),[role=dialog] a[href]')].filter(el=>el.getClientRects().length);if(nodes.length){const first=nodes[0],last=nodes[nodes.length-1];if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus()}else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus()}}}
 };window.addEventListener('keydown',this.keyHandler)},
 beforeUnmount(){window.removeEventListener('keydown',this.keyHandler)},
 watch:{'user.id'(){this.agendaView='';this.resultView='Courses'},modal(value,previous){if(value){if(!previous)this.previousFocus=document.activeElement;this.$nextTick(()=>{const dialog=document.querySelector('[role=dialog]');if(dialog&&!dialog.contains(document.activeElement))dialog.querySelector('button,input')?.focus()})}else if(previous)this.$nextTick(()=>{if(this.previousFocus?.isConnected)this.previousFocus.focus()})}},
 computed:{
  agendaChoices(){
   if(this.isAdmin)return ['Bookings','Sessions','Deadlines'];
   if(this.user?.role==='examiner')return ['Evaluations','Sessions','Deadlines'];
   return ['My bookings','Deadlines','Published results'];
  },
  activeAgenda(){return this.agendaChoices.includes(this.agendaView)?this.agendaView:this.agendaChoices[0]},
  agendaRows(){
   let rows;
   switch(this.activeAgenda){
    case 'Deadlines':
     rows=this.deadlines.map(e=>({id:e.id,name:e.name,when:e.booking_end,detail:e.code+' · Booking closes',state:e.status,open:()=>this.openExam(e)}));break;
    case 'Sessions':
     rows=this.upcomingSessions.map(s=>({id:s.id,name:s.exam_name,when:s.starts_at,detail:(s.location||'Online')+' · '+s.available_seats+' seats available',state:s.status,open:()=>{this.modalError='';this.modal={kind:'calendarSlot',title:s.exam_name,slot:s}}}));break;
    default:{
     let bookings=this.bookings;
     if(this.activeAgenda==='My bookings')bookings=bookings.filter(b=>b.status==='Booked'&&b.starts_at>=this.dashboard.date);
     if(this.activeAgenda==='Published results')bookings=this.publishedBookings;
     if(this.activeAgenda==='Evaluations')bookings=this.pendingQueue;
     bookings=[...bookings].sort((a,b)=>this.activeAgenda==='Bookings'?b.id-a.id:this.activeAgenda==='Published results'?b.starts_at.localeCompare(a.starts_at):a.starts_at.localeCompare(b.starts_at));
     rows=bookings.map(b=>({id:b.id,name:b.exam_name,when:b.starts_at,detail:this.user.role==='student'?b.examiner:b.student,state:this.activeAgenda==='Evaluations'?(b.evaluation_status||'Pending'):b.status,open:()=>this.viewBooking(b)}));
    }
   }
   return rows.slice(0,5)
  },
  resultSeries(){return this.resultView==='Courses'?{labels:this.courseScores.map(c=>c.name),values:this.courseScores.map(c=>Number(c.average)),unit:'Percent'}:this.analytics},
  examTabs(){return this.isAdmin?['Overview','Timeline','Assigned examiners','Rubric','Slots','Bookings','Evaluations','Results','Activity history']:['Overview','Timeline','Rubric','Slots']},
  examReservations(){return this.bookings.filter(b=>b.exam_id===this.selectedExam.id)},
  publishedBookings(){return this.bookings.filter(b=>b.published&&b.marks!=null)},
  roleMetrics(){const result={...this.dashboard.counts};
   if(this.user?.role==='student'){result.slots=this.slots.filter(s=>s.can_book&&!this.hasBooking(s.exam_id)).length;result.upcoming=this.bookings.filter(b=>b.status==='Booked'&&b.starts_at>this.dashboard.date).length;result.average=this.averagePublished}
   return result},
  pendingQueue(){return this.bookings.filter(b=>b.status==='Booked').sort((a,b)=>a.starts_at.localeCompare(b.starts_at))},
  upcomingSessions(){return this.slots.filter(s=>s.starts_at>this.dashboard.date&&!['Cancelled','Completed'].includes(s.status)).slice(0,5)},
  deadlines(){return this.exams.filter(e=>e.booking_end>this.dashboard.date&&!e.published).sort((a,b)=>a.booking_end.localeCompare(b.booking_end)).slice(0,4)},
  courseScores(){const grouped=new Map();for(const b of this.publishedBookings){const values=grouped.get(b.course_name)||[];values.push(b.marks/b.max_marks*100);grouped.set(b.course_name,values)}return [...grouped].map(([name,values])=>({name,average:(values.reduce((s,v)=>s+v,0)/values.length).toFixed(1)}))},
  averagePublished(){const records=this.publishedBookings;return records.length?(records.reduce((sum,b)=>sum+b.marks/b.max_marks*100,0)/records.length).toFixed(1)+'%':'—'},
  rankedCharts(){
   const slots=this.slots.filter(s=>(!this.reportFrom||s.starts_at.slice(0,10)>=this.reportFrom)&&(!this.reportTo||s.starts_at.slice(0,10)<=this.reportTo)&&(!this.reportExam||s.exam_id==this.reportExam)&&(!this.reportCourse||this.exams.some(e=>e.id===s.exam_id&&e.course_id==this.reportCourse))&&s.status!=='Cancelled');
   const ids=new Set(slots.map(s=>s.id)), bookings=this.bookings.filter(b=>ids.has(b.slot_id)&&b.status!=='Cancelled');
   function counts(title,items,fn){const grouped={};items.forEach(x=>{const label=fn(x);grouped[label]=(grouped[label]||0)+1});return {title,labels:Object.keys(grouped),values:Object.values(grouped),unit:'Count'}}
   return [counts('Popular examinations',bookings,b=>b.exam_name),counts('Examiner workload',bookings,b=>b.examiner),counts('Monthly sessions',slots,s=>s.starts_at.slice(0,7)),counts('Evaluation completion',bookings,b=>b.evaluation_status||'Pending'),counts('Booking trends',bookings,b=>b.created_at.slice(0,7)),{title:'Slot utilisation',labels:['Reserved','Available'],unit:'Seats',values:[bookings.length,slots.reduce((n,s)=>n+s.available_seats,0)]}]
  },
  unreadCount(){return this.notifications.filter(n=>!n.read).length},
  wizardFields(){return this.modal?.step?this.modal.fields.filter(f=>wizardGroups[this.modal.step-1].includes(f.key)):this.modal?.fields||[]},
  countdown(){const mins=Math.max(0,Math.ceil((new Date(this.nextBooking?.starts_at)-new Date(this.dashboard.date))/60000));return Math.floor(mins/1440)+'d '+Math.floor(mins%1440/60)+'h '+mins%60+'m'},
  analytics(){
   if(this.isAdmin){const r=this.reports.statuses;return {labels:r.map(x=>x.status),values:r.map(x=>x.count),unit:'Examinations',subtitle:'Examinations by current lifecycle stage'}}
   if(this.user?.role==='examiner')return {labels:['Awaiting evaluation','Draft','Final'],values:[this.bookings.filter(b=>b.status==='Booked'&&!b.evaluation_status).length,...['Draft','Final'].map(s=>this.bookings.filter(b=>b.evaluation_status===s).length)],unit:'Bookings',subtitle:'Evaluation status of your booked students'};
   const r=this.bookings.filter(b=>b.published&&b.marks!=null).sort((a,b)=>a.starts_at.localeCompare(b.starts_at));
   return {labels:r.map(b=>b.exam_name),values:r.map(b=>Number((b.marks/b.max_marks*100).toFixed(1))),unit:'Percent',subtitle:'Your published results by examination'}
  },
  bookingPages(){return Math.max(1,Math.ceil(this.displayBookings.length/this.tableSize))},
  pageBookings(){const index=Math.min(this.tablePage,this.bookingPages)-1;return this.displayBookings.slice(index*this.tableSize,(index+1)*this.tableSize)},
  calendarDate(){return new Date((this.calendarAnchor||this.dashboard.date?.slice(0,10)||calendarKey(new Date()))+'T12:00:00')},
  calendarDays(){const first=new Date(this.calendarDate);if(this.scheduleMode==='Month')first.setDate(1);first.setDate(first.getDate()-(first.getDay()+6)%7);
   const count=this.scheduleMode==='Month'?Math.ceil(((new Date(this.calendarDate.getFullYear(),this.calendarDate.getMonth(),1).getDay()+6)%7+new Date(this.calendarDate.getFullYear(),this.calendarDate.getMonth()+1,0).getDate())/7)*7:7;
   return Array.from({length:count},(_,i)=>{const day=new Date(first);day.setDate(day.getDate()+i);const key=calendarKey(day);return {day:day.getDate(),key,slots:this.filteredSlots.filter(s=>s.starts_at.slice(0,10)===key)}})
  },
  calendarTitle(){if(this.scheduleMode==='Week')return this.calendarDays[0].key+' – '+this.calendarDays[6].key;return this.calendarDate.toLocaleDateString('en-IN',{month:'long',year:'numeric'})},
  searchResults(){const q=this.globalQuery.toLowerCase().trim();if(!q)return [];
   return [...this.exams.map(x=>({kind:'Examination',id:x.id,label:x.name+' · '+x.code,record:x})),...this.bookings.map(x=>({kind:'Booking',id:x.id,label:'#'+x.id+' · '+x.exam_name+' · '+x.student,record:x})),...this.people.map(x=>({kind:'Person',id:x.id,label:x.name+' · '+x.email,record:x}))].filter(x=>x.label.toLowerCase().includes(q)).slice(0,30)
  }
 },
 methods:{
  async showExamTab(tab){this.examTab=tab;if(tab==='Activity history'){const id=this.selectedExam.id;this.examHistory=[];try{const items=await this.api('/exams/'+id+'/activity');if(this.selectedExam.id===id)this.examHistory=items}catch(e){this.modalError=e.message}}}, 
  async changePhase(status){const e=this.selectedExam;await this.modalMutation('/exams/'+e.id,'PUT',{...e,status},'Examination phase updated.')},
  async previewReport(period){try{const r=await this.api('/reports/monthly/'+period);this.modal={kind:'report',title:'Monthly report · '+period,content:r.content}}catch(e){this.error=e.message}},
  icon(item){const paths={Overview:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',Examinations:'M6 3h9l3 3v15H6z M9 11h6 M9 15h6',Courses:'M3 5l9 3 9-3v14l-9 3-9-3z M12 8v14',Slots:'M3 6h18v15H3z M3 11h18 M8 3v5 M16 3v5',Bookings:'M5 3h14v18l-7-4-7 4z',People:'M5 20v-2a7 7 0 0 1 14 0v2 M8 7a4 4 0 1 0 8 0a4 4 0 1 0-8 0',Reports:'M3 3v18h18 M7 17v-5 M12 17V7 M17 17v-8',Notifications:'M4 17h16l-2-4V9a6 6 0 0 0-12 0v4z M10 20h4',Evaluations:'M4 12l5 5L20 6',Results:'M5 3h14v18H5z M8 9h8 M8 13h8',History:'M3 12a9 9 0 1 0 2-6 M3 3v5h5 M12 7v6l4 2',Menu:'M3 6h18 M3 12h18 M3 18h18'};
   return '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="'+(paths[item]||paths.Examinations)+'"/></svg>'
  },
  pageName(page){return ({Overview:'Dashboard',People:'Students and examiners',History:'History and downloads',Slots:this.user?.role==='student'?'Available slots':'Slot management',Examinations:this.user?.role==='examiner'?'Assigned examinations':'Examinations'})[page]||page},
  async signOut(){try{await this.api('/logout','POST',{})}catch(e){if(e.status!==401){this.error=e.message;return}}this.logout()},
  openSearch(){this.globalQuery='';this.modalError='';this.modal={kind:'search',title:'Search ExamHub'};this.$nextTick(()=>document.getElementById('global-search')?.focus())},
  selectSearch(hit){if(hit.kind==='Person')this.editPerson(hit.record);else if(hit.kind==='Booking')this.viewBooking(hit.record);else this.openExam(hit.record)},
  async markRead(id){try{await this.api('/notifications/read','PATCH',id?{id}:{});await this.refresh({quiet:true})}catch(e){this.modalError=this.error=e.message}},
  openSchedule(exam){this.closeModal();this.examFilter=exam.id;this.go('Slots',true);this.scheduleMode='Month';this.calendarAnchor=this.slots.find(s=>s.exam_id===exam.id&&s.can_book)?.starts_at.slice(0,10)||''},
  shiftCalendar(delta){const day=new Date(this.calendarDate);if(this.scheduleMode==='Month'){day.setDate(1);day.setMonth(day.getMonth()+delta)}else day.setDate(day.getDate()+7*delta);this.calendarAnchor=calendarKey(day)},
  advanceWizard(){const f=this.form;this.modalError='';
   if(this.modal.step===3&&!(f.slot_start<f.slot_end&&f.slot_end<=f.booking_start&&f.booking_start<f.booking_end&&f.booking_end<f.exam_start&&f.exam_start<f.exam_end))this.modalError='Check the dates. Slot creation must end before booking, and booking must close before the examination period.';
   if(this.modal.step===4&&!f.examiner_ids.length)this.modalError='Assign at least one examiner.';
   if(this.modal.step===5){if(!f.criteria.length||Math.abs(f.criteria.reduce((sum,c)=>sum+Number(c.max_marks),0)-Number(f.max_marks))>0.001)this.modalError='Criterion maxima must add up to '+f.max_marks+' marks.';else f.criteria.forEach(c=>c.weight=Number(c.max_marks)/Number(f.max_marks)*100)}
   if(!this.modalError)this.modal.step++
  },
  async confirmBooking(){const slot=this.modal.slot;this.busy=true;this.modalError='';try{const result=await this.api('/bookings','POST',{slot_id:slot.id});await this.refresh();const booking=this.bookings.find(b=>b.id===result.id);if(booking)this.viewBooking(booking);else this.modal=null;this.success='Booking #'+result.id+' confirmed.'}catch(e){this.modalError=e.message;await this.refresh({quiet:true}).catch(()=>{})}finally{this.busy=false}},
  confirmEvaluation(){this.modalError='';this.modal={kind:'evaluationConfirm',title:'Submit final evaluation?',message:'The total of '+this.evaluationTotal+' marks and feedback will be locked after submission.',previous:this.modal}},
  confirmPublish(){return this.modalMutation('/exams/'+this.selectedExam.id+'/publish','POST',{},'Results published. Students have been notified.')}
 }
};