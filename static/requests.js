/* Booking conversations are shared by their student, examiner and administrators.
   Slot conversations are visible to the assigned examiner and administrators. */
const ChangeRequests = {
  data() {
    return {
      changeRequests: [],
      requestFilter: 'All',
      requestQuery: '',
      requestThread: null,
      requestLoad: 0,
      requestDraft: {recipient:'',target: '', subject: '', message: ''},
      replyBody: '',
      decision: ''
    };
  },
  computed: {
    openRequestCount() {
      return this.changeRequests.filter(item => item.status === 'Open').length;
    },
    filteredRequests() {
      const q = this.requestQuery.trim().toLowerCase();
      return this.changeRequests.filter(item =>
        (this.requestFilter === 'All' || item.status === this.requestFilter) &&
        [item.subject, item.exam_name, item.requester, '#' + item.id].join(' ').toLowerCase().includes(q)
      );
    },
    requestTargets() {
      const label = (kind, record) =>
        kind + ' #' + record.id + ' · ' + record.exam_name + ' · ' +
        (kind === 'Booking' && this.user.role !== 'student' ? record.student + ' · ' : '') +
        this.date(record.starts_at) + ' · ' + record.status;
      const targets = this.bookings.map(record => ({value:'booking:' + record.id, label:label('Booking',record)}));
      if (this.user?.role !== 'student') {
        for (const record of this.slots) targets.push({value:'slot:' + record.id, label:label('Slot',record)});
      }
      return targets;
    },
    recipientOptions() {
      const [kind,id]=this.requestDraft.target.split(':');
      const record=(kind==='booking'?this.bookings:this.slots).find(r=>r.id===Number(id));
      if(!record)return [];
      const roles=[];
      if(kind==='booking'&&this.user.role!=='student')roles.push({value:'student',label:'Student · '+record.student});
      if(this.user.role!=='examiner')roles.push({value:'examiner',label:'Examiner · '+record.examiner});
      if(this.user.role!=='admin')roles.push({value:'admin',label:'Administrator'});
      if(roles.length>1)roles.push({value:'shared',label:'Everyone involved · '+roles.map(r=>r.label.split(' · ')[0]).join(' and ')});
      return roles;
    },
    requestAction() {
      if (!this.isAdmin || this.requestThread?.status !== 'Approved') return null;
      const request = this.requestThread;
      if (request.booking_id != null) {
        const booking = this.bookings.find(item => item.id === request.booking_id);
        if (booking?.status === 'Booked' && !booking.evaluation_status && !booking.published) {
          return {label:'Manage booking', booking};
        }
      } else {
        const slot = this.slots.find(item => item.id === request.slot_id);
        if (slot && !['Cancelled','Completed'].includes(slot.status) && !slot.published) {
          return {label:'Manage slot', slot};
        }
      }
      return null;
    }
  },
  methods: {
    requestAudience(r){
      if(r.recipient_id)return r.recipient_role==='admin'?'Administrator · '+r.recipient_name:(r.recipient_role==='student'?'Student':'Examiner')+' · '+r.recipient_name;
      return r.booking_id?'Student, examiner and administrator':'Examiner and administrator';
    },
    resetChangeRequests() {
      this.changeRequests = [];
      this.requestThread = null;
      this.requestLoad++;
      this.requestQuery = '';
      this.requestFilter = 'All';
      this.requestDraft = {recipient:'',target:'',subject:'',message:''};
      this.replyBody = this.decision = '';
    },
    composeChangeRequest(kind, record) {
      this.modalError = '';
      this.requestDraft = {recipient:'',target:record ? kind + ':' + record.id : '', subject:'', message:''};
      this.modal = {kind:'requestCompose', title:'New change request'};
    },
    async createChangeRequest() {
      if (this.busy) return;
      const {target,subject,message} = this.requestDraft;
      if (!this.requestTargets.some(item => item.value === target) || !subject.trim() || !message.trim()) {
        this.modalError = 'Choose a record and enter a subject and message.';
        return;
      }
      if(!this.recipientOptions.some(o=>o.value===this.requestDraft.recipient)){
        this.modalError='Choose who should receive your message.';return;
      }
      const [kind,id] = target.split(':');
      const token = this.token;
      this.busy = true;
      this.modalError = '';
      try {
        const created = await this.api('/change-requests','POST',{[kind+'_id']:Number(id),recipient_role:this.requestDraft.recipient,subject:subject.trim(),message:message.trim()});
        if (token !== this.token) return;
        this.modal = null;
        this.requestFilter = 'All';
        this.requestQuery = '';
        this.page = 'Change requests';
        this.mobileNav = false;
        this.success = 'Change request #' + created.id + ' sent.';
        await this.openRequestThread(created.id);
        if (token === this.token) await this.refresh({quiet:true});
      } catch (error) {
        if (token === this.token) {
          if (this.modal?.kind === 'requestCompose') this.modalError = error.message;
          else this.error = error.message;
        }
      } finally {
        if (token === this.token) this.busy = false;
      }
    },
    async openRequestThread(id) {
      this.requestThread = null;
      this.replyBody = this.decision = this.modalError = '';
      this.modal = {kind:'requestThread',title:'Change request #' + id,requestId:id};
      await this.loadRequest(id);
    },
    async loadRequest(id) {
      const token = this.token;
      const sequence = ++this.requestLoad;
      const current = () => token === this.token && sequence === this.requestLoad &&
        this.modal?.kind === 'requestThread' && this.modal.requestId === id;
      try {
        const thread = await this.api('/change-requests/' + id);
        if (current()) this.requestThread = thread;
      } catch (error) {
        if (current()) {
          this.modalError = error.message;
          if ([403,404].includes(error.status)) this.requestThread = null;
        }
      }
    },
    async syncRequestThread() {
      if (this.modal?.kind !== 'requestThread') return;
      const id = this.modal.requestId;
      const summary = this.changeRequests.find(item => item.id === id);
      if (!summary) {
        this.requestThread = null;
        await this.loadRequest(id);
        return;
      }
      if (!this.requestThread || summary.message_count !== this.requestThread.message_count ||
          summary.status !== this.requestThread.status || summary.updated_at !== this.requestThread.updated_at) {
        await this.loadRequest(id);
      }
    },
    async submitRequestReply() {
      const request = this.requestThread;
      if (this.busy || !request || request.status !== 'Open') return;
      const message = this.replyBody.trim();
      if (!message) {
        this.modalError = this.decision ? 'Enter a reason for your decision.' : 'Enter a reply.';
        return;
      }
      const token = this.token;
      const id = request.id;
      this.busy = true;
      this.modalError = '';
      try {
        const isDecision = this.isAdmin && !!this.decision;
        await this.api('/change-requests/' + id + (isDecision ? '/decision' : '/messages'),'POST',
          isDecision ? {status:this.decision,message} : {message});
        if (token !== this.token) return;
        this.replyBody = this.decision = '';
        await this.loadRequest(id);
        if (token === this.token) await this.refresh({quiet:true});
      } catch (error) {
        if (token === this.token && this.modal?.requestId === id) {
          this.modalError = error.message;
          if (error.status === 409) await this.loadRequest(id);
        }
      } finally {
        if (token === this.token) this.busy = false;
      }
    },
    manageRequestRecord() {
      const action = this.requestAction;
      if (action?.slot) this.editSlot(action.slot);
      else if (action?.booking) this.moveBooking(action.booking);
    }
  }
};