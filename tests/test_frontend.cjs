// Component logic checks use Node's standard library; no additional test framework.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'../static/app.js'),'utf8');

function workspace(role='student'){
 let component;const storage=new Map();const listeners=new Map();let interval;
 const context={Vue:{createApp(value){component=value;return {mount(){}}}},sessionStorage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)},window:{addEventListener:(k,v)=>listeners.set(k,v),removeEventListener:k=>listeners.delete(k),scrollTo(){}},setInterval:fn=>(interval=fn,1),clearInterval(){},setTimeout,console,URL,Intl,Date};
 vm.runInNewContext(fs.readFileSync(require('node:path').join(__dirname,'../static/examhub.js'),'utf8'),context);vm.runInNewContext(fs.readFileSync(require('node:path').join(__dirname,'../static/requests.js'),'utf8'),context);vm.runInNewContext(source,context);
 const app=Object.assign({},...component.mixins.map(m=>m.data()),component.data());component.methods=Object.assign({},...component.mixins.map(m=>m.methods),component.methods);component.computed=Object.assign({},...component.mixins.map(m=>m.computed),component.computed);
 for(const [key,fn]of Object.entries(component.methods))app[key]=fn.bind(app);
 for(const [key,fn]of Object.entries(component.computed))Object.defineProperty(app,key,{get:fn.bind(app)});
 app.user={id:role==='admin'?1:role==='examiner'?2:4,name:'Test Person',role,email:'test@emp.local'};app.token='session-'+role;
 const responses={'/change-requests':[],'/me':app.user,'/dashboard':{counts:{bookings:1},activity:[],date:'2026-11-30T12:00:00',timezone:'Asia/Kolkata'},'/exams':[{id:1,name:'New Exam',code:'CS1',type:'Viva',status:'Booking Open'}],'/courses':[{id:1,name:'Course'}],'/slots':[{id:1,exam_id:1,available_seats:2}],'/bookings':[{id:1,exam_id:1,exam_name:'New Exam',examiner:'Current Examiner',student:'Test Person',status:'Booked',marks:null}],'/notifications':[{message:'New notification'}],'/exports':[{id:'job',status:'Completed'}],'/users':[{id:2,name:'Examiner'}],'/reports':{statuses:[{status:'Booking Open',count:1}],trends:[],workload:[],courses:[]},'/exams/1/rubrics':[{id:1,name:'New criterion',max_marks:10,weight:100}]};
 const calls=[];app.api=async(path)=>{calls.push(path);return structuredClone(responses[path])};
 return {app,component,responses,calls,listeners,get interval(){return interval}};
}

test('each role refreshes every shared collection and its own role data',async()=>{
 for(const role of ['admin','examiner','student']){const {app,calls}=workspace(role);await app.refresh({quiet:true});for(const path of ['/me','/dashboard','/exams','/courses','/slots','/bookings','/notifications'])assert.ok(calls.includes(path));assert.equal(app.slots[0].available_seats,2);if(role==='admin'){assert.equal(app.people[0].id,2);assert.equal(app.reports.statuses[0].count,1)}if(role==='student')assert.equal(app.jobs[0].status,'Completed');assert.ok(app.lastSynced)}
});
test('mounted polling and window focus both refresh the entire workspace',async()=>{
 const env=workspace();await env.component.mounted.call(env.app);env.calls.length=0;await env.interval();await new Promise(setImmediate);assert.ok(env.calls.includes('/bookings'));assert.ok(env.calls.includes('/slots'));assert.ok(env.calls.includes('/exams'));assert.ok(env.calls.includes('/dashboard'));env.calls.length=0;env.listeners.get('focus')();await new Promise(setImmediate);assert.ok(env.calls.includes('/bookings'));env.component.beforeUnmount.call(env.app);assert.equal(env.listeners.has('focus'),false);
});
test('automatic refresh preserves unsaved profile and evaluation edits',async()=>{
 const {app}=workspace();app.page='Profile';app.profile={name:'Unsaved name',password:'Unsaved password'};app.modal={kind:'evaluate'};app.evaluation={scores:{1:7},remarks:'Unsaved feedback'};await app.refresh({quiet:true});assert.equal(app.profile.name,'Unsaved name');assert.equal(app.profile.password,'Unsaved password');assert.equal(app.evaluation.remarks,'Unsaved feedback');
});
test('open booking details update when another role changes or publishes them',async()=>{
 const {app,responses}=workspace();app.modal={kind:'booking'};app.selectedBooking={id:1,examiner:'Old Examiner',marks:null};responses['/bookings'][0].examiner='Reassigned Examiner';responses['/bookings'][0].marks=85;responses['/bookings'][0].published=1;await app.refresh({quiet:true});assert.equal(app.selectedBooking.examiner,'Reassigned Examiner');assert.equal(app.selectedBooking.marks,85);
});
test('reassigned examiner loses open booking details after synchronization',async()=>{
 const {app,responses}=workspace('examiner');app.modal={kind:'booking'};app.selectedBooking={id:99};responses['/bookings']=[];await app.refresh({quiet:true});assert.equal(app.modal,null);
});
test('open examination details refresh state and rubric',async()=>{
 const {app}=workspace('examiner');app.modal={kind:'exam'};app.selectedExam={id:1,name:'Old name'};app.rubric=[];await app.refresh({quiet:true});assert.equal(app.selectedExam.name,'New Exam');assert.equal(app.rubric[0].name,'New criterion');
});
test('late responses from a previous account cannot overwrite a new account',async()=>{
 const {app}=workspace('admin');let release;const pending=new Promise(resolve=>release=resolve);app.api=()=>pending;const refresh=app.refresh();app.logout();app.user={name:'Student',role:'student'};app.token='different-session';release({name:'Old admin data'});await refresh;assert.equal(app.user.name,'Student');assert.equal(app.exams.length,0);assert.equal(app.people.length,0);
});
test('inactive accounts are signed out and old private state is cleared',async()=>{
 const {app}=workspace('admin');app.people=[{name:'Private record'}];app.profile={password:'private'};app.api=async()=>{const e=new Error('Your account is inactive.');e.status=403;throw e};await assert.rejects(app.refresh());assert.equal(app.user,null);assert.equal(app.token,'');assert.equal(app.people.length,0);assert.equal(Object.keys(app.profile).length,0);assert.match(app.error,/inactive/);
});
test('page navigation requests a fresh shared state',async()=>{
 const {app,calls}=workspace();app.go('Results');await new Promise(setImmediate);assert.ok(calls.includes('/bookings'));assert.equal(app.page,'Results');
});
test('administrators can see completed and cancelled bookings and filter by status',()=>{
 const {app}=workspace('admin');app.page='Bookings';app.bookings=[{status:'Booked'},{status:'Completed'},{status:'Cancelled'}];assert.equal(app.displayBookings.length,3);app.statusFilter='Cancelled';assert.equal(app.displayBookings.length,1);assert.equal(app.displayBookings[0].status,'Cancelled');
});
test('an examination hidden during refresh closes its dialog without ending the session',async()=>{
 const {app}=workspace();app.modal={kind:'exam'};app.selectedExam={id:1};const original=app.api;app.api=async path=>{if(path.endsWith('/rubrics')){const error=new Error('No longer available');error.status=403;throw error}return original(path)};await app.refresh({quiet:true});assert.equal(app.modal,null);assert.ok(app.user);
});
test('slot examiner options contain only assigned active examiners',()=>{
 const {app,component}=workspace('admin');app.exams=[{id:7,examiner_ids:[3]}];app.people=[{id:2,role:'examiner',active:1,name:'Not assigned'},{id:3,role:'examiner',active:1,name:'Assigned'},{id:4,role:'examiner',active:0,name:'Inactive'}];app.modal={kind:'form',path:'/slots',fields:[{key:'examiner_id',options:[]}]};app.form={exam_id:7,examiner_id:2};component.watch['form.exam_id'].call(app,7);assert.equal(app.modal.fields[0].options.length,1);assert.equal(app.modal.fields[0].options[0].value,3);assert.equal(app.form.examiner_id,'');
});
test('role navigation, search, booking filters and safe meeting URLs',()=>{
 const {app}=workspace('student');assert.ok(!app.navigation.includes('People'));app.exams=[{id:1,name:'Database Viva',code:'CS2002',type:'Viva',status:'Booking Open'}];app.search='database';assert.equal(app.filteredExams.length,1);app.search='absent';assert.equal(app.filteredExams.length,0);assert.equal(app.safeLink('javascript:alert(1)'),null);assert.equal(app.safeLink('https://example.com/meeting'),'https://example.com/meeting');app.bookings=[{exam_id:1,status:'Cancelled'}];assert.equal(app.hasBooking(1),false);app.bookings[0].status='Booked';assert.equal(app.hasBooking(1),true);
});

test('new subject exam opens six-step wizard and validates direct rubric maxima',async()=>{
 const {app}=workspace('admin');await app.editExam();assert.equal(app.modal.step,1);assert.equal(app.form.status,'Draft');
 app.modal.step=4;app.advanceWizard();assert.equal(app.modal.step,4);
 app.form.examiner_ids=[2];app.advanceWizard();assert.equal(app.modal.step,5);
 app.form.criteria=[{name:'Theory',max_marks:35},{name:'Practical',max_marks:60}];app.advanceWizard();assert.equal(app.modal.step,5);
 app.form.criteria[0].max_marks=40;app.advanceWizard();assert.equal(app.modal.step,6);assert.equal(app.form.criteria[1].weight,60);
});
test('calendar dates use institution dates and filter the selected examination',()=>{
 const {app}=workspace('examiner');app.calendarAnchor='2026-12-01';app.scheduleMode='Week';app.examFilter=7;
 app.slots=[{exam_id:7,starts_at:'2026-12-01T09:00:00',exam_name:'Viva'},{exam_id:8,starts_at:'2026-12-01T11:00:00',exam_name:'Practical'}];
 assert.equal(app.calendarDays[0].key,'2026-11-30');assert.equal(app.calendarDays[1].slots.length,1);
 app.shiftCalendar(1);assert.equal(app.calendarDays[0].key,'2026-12-07');
});
test('student sees a confirmation only after the reservation commits',async()=>{
 const {app}=workspace();const slot={id:52,exam_id:4};app.book(slot);assert.equal(app.modal.kind,'book');
 app.api=async()=>{throw new Error('This slot is full.')};app.refresh=async()=>{};await app.confirmBooking();
 assert.equal(app.modal.kind,'book');assert.equal(app.success,'');assert.match(app.modalError,/full/);
 app.api=async()=>({id:72});app.refresh=async()=>{app.bookings=[{id:72,exam_id:4}]};await app.confirmBooking();
 assert.equal(app.modal.kind,'booking');assert.equal(app.selectedBooking.id,72);assert.match(app.success,/#72/);
});

test('existing slot keeps its examination name and identifier in admin edit mode',()=>{
 const {app}=workspace('admin');
 app.exams=[{id:7,name:'Database Practical',status:'Booking Open',slot_creation_open:false,examiner_ids:[2]}];
 app.people=[{id:2,name:'Assigned examiner',role:'examiner',active:1},{id:3,name:'Other examiner',role:'examiner',active:1}];
 app.editSlot({id:12,exam_id:7,exam_name:'Database Practical',examiner_id:2,capacity:4,available_seats:3,status:'Available'});
 assert.equal(app.form.exam_id,7);
 assert.equal(app.form.exam_name,'Database Practical');
 assert.ok(app.modal.fields.find(f=>f.key==='exam_name').readonly);
 assert.equal(app.modal.fields.find(f=>f.key==='examiner_id').options.length,1);
 assert.equal(app.modal.fields.find(f=>f.key==='capacity').min,1);
});
test('examiner sees relevant details for a locked session and can edit an eligible session',()=>{
 const {app}=workspace('examiner');
 const slot={id:12,exam_id:7,exam_name:'Database Practical',examiner_id:app.user.id,status:'Available',capacity:4,available_seats:4};
 app.exams=[{id:7,name:'Database Practical',slot_creation_open:false}];
 app.editSlot(slot);assert.equal(app.modal.kind,'calendarSlot');assert.equal(app.modal.title,slot.exam_name);
 app.exams[0].slot_creation_open=true;
 app.editSlot(slot);assert.equal(app.modal.kind,'form');assert.equal(app.form.exam_name,slot.exam_name);
 app.editSlot({...slot,available_seats:3});assert.equal(app.modal.kind,'calendarSlot');
});

test('new booking requests use the linked record and open the saved conversation',async()=>{
 const {app}=workspace();app.bookings=[{id:7,exam_name:'Viva',starts_at:'2026-12-03T10:00',status:'Booked'}];app.composeChangeRequest('booking',app.bookings[0]);
 app.requestDraft.recipient='admin';app.requestDraft.subject='Move my booking';app.requestDraft.message='Can I attend in the afternoon?';
 const calls=[];const thread={id:9,booking_id:7,exam_name:'Viva',status:'Open',messages:[],message_count:1};
 app.api=async(path,method,body)=>{calls.push({path,method,body});return method==='POST'?{id:9}:thread};
 app.refresh=async()=>{};await app.createChangeRequest();
 assert.equal(calls[0].path,'/change-requests');assert.equal(calls[0].body.recipient_role,'admin');assert.equal(calls[0].body.booking_id,7);assert.equal(calls[0].body.slot_id,undefined);
 assert.equal(app.page,'Change requests');assert.equal(app.modal.kind,'requestThread');assert.equal(app.requestThread.id,9);
});
test('only admins see decision controls and an approved thread links to an eligible record',async()=>{
 const {app}=workspace('admin');app.modal={kind:'requestThread',requestId:8};app.requestThread={id:8,status:'Open',booking_id:12};app.bookings=[{id:12,status:'Booked'}];
 app.replyBody='The 11 am slot is suitable.';app.decision='Approved';const calls=[];
 app.api=async(path,method,body)=>{calls.push({path,method,body});return {id:8,status:'Approved',booking_id:12}};app.refresh=async()=>{};await app.submitRequestReply();
 assert.equal(calls[0].path,'/change-requests/8/decision');assert.equal(calls[0].body.status,'Approved');
 assert.equal(app.requestAction.booking.id,12);app.user.role='student';assert.equal(app.requestAction,null);
});
test('thread sync picks up a reply while preserving an unsent message',async()=>{
 const {app}=workspace('examiner');app.modal={kind:'requestThread',requestId:10};app.requestThread={id:10,status:'Open',message_count:1};
 app.changeRequests=[{id:10,status:'Open',message_count:2}];app.replyBody='My draft reply';
 app.api=async()=>({id:10,status:'Open',message_count:2,messages:[{body:'Question'},{body:'Response'}]});
 await app.syncRequestThread();assert.equal(app.requestThread.messages.length,2);assert.equal(app.replyBody,'My draft reply');
});
test('logout clears private request data and late detail responses stay discarded',async()=>{
 const {app}=workspace();app.changeRequests=[{id:1,status:'Open'}];let release;app.api=()=>new Promise(resolve=>release=resolve);
 const pending=app.openRequestThread(1);app.logout();release({id:1,messages:[{body:'Private'}]});await pending;
 assert.equal(app.requestThread,null);assert.equal(app.changeRequests.length,0);assert.equal(app.replyBody,'');
});

