window.SleevesView = {
  props: ["rows"],
  emits: ["refresh"],
  data() {
    return { detail: {} };
  },
  async mounted() {
    await this.loadFirst();
  },
  methods: {
    async loadFirst() {
      if (!this.rows.length) return;
      try {
        this.detail = await BasisAPI.sleeve(this.rows[0].id);
      } catch (e) { this.detail = {}; }
    },
    async pick(id) {
      try { this.detail = await BasisAPI.sleeve(id); } catch (e) { this.detail = { err: e.message }; }
    }
  },
  template: `
  <div>
    <div class="panel">
      <h3>策略纸面簿</h3>
      <table>
        <thead><tr><th>编码</th><th>名称</th><th>负责人</th><th>权益</th><th>敞口上限</th><th>状态</th><th></th></tr></thead>
        <tbody>
          <tr v-for="r in rows" :key="r.id">
            <td>{{ r.code }}</td><td>{{ r.title }}</td><td>{{ r.owner }}</td>
            <td>{{ r.base_equity }}</td><td>{{ r.max_gross_exposure }}</td>
            <td><span class="tag" :class="r.status==='active'?'ok':(r.status==='frozen'?'warn':'')">{{ r.status }}</span></td>
            <td><button class="btn secondary" @click="pick(r.id)">委托进度</button></td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="panel" v-if="detail && detail.id">
      <h3>{{ detail.code }} 委托进度（累加修锚：filled_qty 与成交合计同账）</h3>
      <table>
        <thead><tr><th>委托</th><th>委托量</th><th>正式 filled_qty</th><th>成交表合计</th><th>笔数</th><th>状态</th><th>账实</th></tr></thead>
        <tbody>
          <tr v-for="t in (detail.tickets || [])" :key="t.id">
            <td>{{ t.code }}</td><td>{{ t.qty }}</td><td>{{ t.filled_qty }}</td>
            <td>{{ t.fill_total }}</td><td>{{ t.fill_count || 0 }}</td><td>{{ t.status }}</td>
            <td><span class="tag" :class="t.accounted ? 'ok' : 'warn'">{{ t.accounted ? '账实一致' : '账实不符' }}</span></td>
          </tr>
          <tr v-if="!(detail.tickets || []).length"><td colspan="7" class="meta">暂无委托</td></tr>
        </tbody>
      </table>
    </div>
  </div>`
};
