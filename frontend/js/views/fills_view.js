window.FillsView = {
  props: ["rows"],
  computed: {
    byTicket() {
      const map = {};
      for (const r of this.rows) {
        const key = r.ticket_id == null ? "none" : r.ticket_id;
        if (!map[key]) map[key] = { ticket_id: r.ticket_id, qty: 0, count: 0, fee: 0 };
        map[key].qty += r.qty;
        map[key].count += 1;
        map[key].fee += r.fee || 0;
      }
      return Object.values(map).sort((a, b) => (a.ticket_id || 0) - (b.ticket_id || 0));
    }
  },
  template: `
  <div>
    <div class="panel">
      <h3>成交回报（逐笔分段量，累加修锚：同委托分段合计须等于正式 filled_qty）</h3>
      <table>
        <thead><tr><th>编码</th><th>委托</th><th>簿</th><th>标的</th><th>方向</th><th>价格</th><th>数量</th><th>手续费</th><th>来源</th></tr></thead>
        <tbody>
          <tr v-for="r in rows" :key="r.id">
            <td>{{ r.code }}</td><td>{{ r.ticket_id }}</td><td>{{ r.sleeve_id }}</td><td>{{ r.instrument_id }}</td>
            <td>{{ r.side }}</td><td>{{ r.price }}</td><td>{{ r.qty }}</td><td>{{ r.fee }}</td><td>{{ r.source }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="panel">
      <h3>按委托成交分段小计</h3>
      <table>
        <thead><tr><th>委托</th><th>成交笔数</th><th>分段成交量合计</th><th>手续费合计</th></tr></thead>
        <tbody>
          <tr v-for="g in byTicket" :key="g.ticket_id">
            <td>{{ g.ticket_id }}</td><td>{{ g.count }}</td><td>{{ g.qty }}</td><td>{{ g.fee }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>`
};
