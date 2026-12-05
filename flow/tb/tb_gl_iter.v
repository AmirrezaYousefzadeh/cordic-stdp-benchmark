`timescale 1ns/1ps
// tb_gl_iter.v: gate-level (and RTL) testbench of the iterative units (start, n -> busy, done, y), adapted from
// tb/tb_iter.v. The checks are those of tb/tb_iter.v, every cycle:
//   - while an operation runs: busy = 1, done = 0;
//   - in its done cycle: done = 1, busy = 0 and y equals the golden model's y (bit-exact, 4-state compare); the done
//     cycle comes exactly `lat` cycles after the start cycle when the record states a latency (lat = 0: not checked,
//     for units whose latency depends on the input; the wait is then bounded by MAXLAT);
//   - afterwards, until the next start is accepted: done = 0, busy = 0 and y unchanged;
//   - random start pulses and random n while busy must be ignored (records with junk and rndn);
//   - during reset start = 1 with random n: busy and done must stay 0.
// Differences: the sequence comes from a record file (flow/stim.py: the exhaustive vectors, or the operand stream of a
// power window), one record per operation; the clock period is CLK_PERIOD_NS; inputs change and outputs are sampled
// at the points of tb_gl_common.vh; the routed netlist is annotated with its SDF.
// The testbench plays a controller that starts the next operation in the done cycle (back to back, as the unit
// allows): it looks at busy and done at T_WIN, where these registered outputs have settled, and gives the start at
// T_IN of the same cycle. At T_OUT it checks that what it saw at T_WIN was the settled value.
// Record, most significant first: wend, wstart, idle, junk, rndn, gap[16], lat[8], n[NB], y[FO+1] (flow/stim.py).
// Defines: DUT, NB, FO, MAXLAT, MAXREC, CLK_PERIOD_NS [, SDF_ANNOTATE].
module tb_gl_iter;
  localparam integer NB = `NB;
  localparam integer FO = `FO;
  localparam integer RW = NB + FO + 30;

`include "tb_gl_common.vh"

  reg           rst_n = 1'b0;
  reg           start = 1'b1;
  reg  [NB-1:0] n     = {NB{1'b0}};
  wire          busy;
  wire          done;
  wire [FO:0]   y;

  `DUT dut (.clk(clk), .rst_n(rst_n), .start(start), .n(n), .busy(busy), .done(done), .y(y));

  reg  [RW-1:0] rec [0:`MAXREC-1];
  reg  [RW-1:0] r;
  integer c, ri, seed, gap_left, elapsed, cur_lat, cur_gap;
  integer lat_min, lat_max, lat_sum, lat_cnt;
  reg           op_active, was_active, do_start, have_y, chk_y, exp_busy, exp_done, pk_busy, pk_done;
  reg           cur_junk, cur_rndn, idle_rndn, finished;
  reg  [FO:0]   cur_y, hold_y, exp_y;
  reg  [NB-1:0] cur_n, held_n;

  task report_error(input [255:0] what);
    begin
      errors = errors + 1;
      if (errors <= 10)
        $display("ERROR cycle %0d: %0s: n=%0d expected busy=%b done=%b y=%0d, got busy=%b done=%b y=%0d",
                 cycles, what, cur_n, exp_busy, exp_done, exp_y, busy, done, y);
    end
  endtask

  initial begin
    tb_setup;
    $readmemh(seq_file, rec, 0, nrec - 1);
    if (^rec[0] === 1'bx || ^rec[nrec-1] === 1'bx) begin
      $display("FAIL: the stimulus file is missing or has fewer than %0d records", nrec);
      $finish_and_return(1);
    end
    seed = 20261204;
    lat_min = 1 << 30; lat_max = 0; lat_sum = 0; lat_cnt = 0;
    op_active = 1'b0; have_y = 1'b0; gap_left = 0; ri = 0; finished = 1'b0;
    cur_junk = 1'b0; cur_rndn = 1'b0; idle_rndn = 1'b0; cur_lat = 0; cur_gap = 0; elapsed = 0;
    cur_y = {(FO+1){1'b0}}; hold_y = {(FO+1){1'b0}}; exp_y = {(FO+1){1'b0}};
    cur_n = {NB{1'b0}}; held_n = {NB{1'b0}};
    exp_busy = 1'b0; exp_done = 1'b0;
    // reset with start = 1 and random n: the unit must stay idle; then one idle cycle after the reset
    n = $random(seed);
    for (c = 0; c < RESET_EDGES; c = c + 1) begin
      @(posedge clk);
      cycles = c;
      #(T_IN);
      if (c < RESET_EDGES - 1) n = $random(seed);
      else begin rst_n = 1'b1; start = 1'b0; end
      #(T_OUT - T_IN);
      if (busy !== 1'b0 || done !== 1'b0) begin
        errors = errors + 1;
        $display("ERROR: busy = %b, done = %b during or right after reset", busy, done);
      end
    end
    held_n = n;
    c = RESET_EDGES;
    while (!finished) begin
      @(posedge clk);
      cycles = c;
      #(T_WIN);
      pk_busy = busy;
      pk_done = done;
      was_active = op_active;
      // what this cycle must show
      if (op_active) begin
        elapsed = elapsed + 1;
        if (pk_done === 1'b1) begin                 // the done cycle of the running operation
          exp_busy = 1'b0; exp_done = 1'b1; chk_y = 1'b1; exp_y = cur_y;
          if (cur_lat != 0 && elapsed != cur_lat) begin
            errors = errors + 1;
            if (errors <= 10) $display("ERROR cycle %0d: done after %0d cycles, the stated latency is %0d (n=%0d)",
                                       cycles, elapsed, cur_lat, cur_n);
          end
          if (elapsed < lat_min) lat_min = elapsed;
          if (elapsed > lat_max) lat_max = elapsed;
          lat_sum = lat_sum + elapsed; lat_cnt = lat_cnt + 1;
          checked = checked + 1;
          op_active = 1'b0; have_y = 1'b1; hold_y = cur_y; gap_left = cur_gap; idle_rndn = cur_rndn; held_n = cur_n;
        end else begin
          exp_busy = 1'b1; exp_done = 1'b0; chk_y = 1'b0;
          if (elapsed >= `MAXLAT) begin
            $display("FAIL: no done %0d cycles after the start (n=%0d)", elapsed, cur_n);
            $finish_and_return(1);
          end
        end
      end else begin
        exp_busy = 1'b0; exp_done = 1'b0; chk_y = have_y; exp_y = hold_y;
      end
      // what to drive in this cycle: a start may be given in an idle cycle or in a done cycle
      do_start = 1'b0;
      if (!op_active) begin
        while (!do_start && gap_left == 0 && ri < nrec) begin
          r = rec[ri];
          ri = ri + 1;
          if (r[FO+NB+29]) window_end;
          if (r[FO+NB+28]) window_start;
          if (r[FO+NB+27]) begin                    // an idle record: gap idle cycles
            gap_left = r[FO+NB+24:FO+NB+9];
            idle_rndn = r[FO+NB+25];
            held_n = r[FO+NB:FO+1];
          end else begin
            do_start = 1'b1;
            cur_y = r[FO:0];
            cur_n = r[FO+NB:FO+1];
            cur_lat = r[FO+NB+8:FO+NB+1];
            cur_gap = r[FO+NB+24:FO+NB+9];
            cur_rndn = r[FO+NB+25];
            cur_junk = r[FO+NB+26];
            if (in_window) win_ops = win_ops + 1;
          end
        end
        if (!do_start) begin
          if (gap_left > 0) gap_left = gap_left - 1;
          else finished = 1'b1;                     // every record done: this is the last cycle
        end
      end
      #(T_IN - T_WIN);
      if (do_start) begin
        start = 1'b1;
        n = cur_n;
        elapsed = 0;
      end else if (op_active) begin                 // busy: junk must be ignored
        start = cur_junk ? $random(seed) : 1'b0;
        if (cur_rndn) n = $random(seed);
      end else begin
        start = 1'b0;
        if (idle_rndn) n = $random(seed); else n = held_n;
      end
      #(T_OUT - T_IN);
      if (busy !== exp_busy || done !== exp_done)
        report_error(was_active ? "busy/done during the operation or at its end" : "busy/done while idle");
      else if (chk_y && y !== exp_y)
        report_error(exp_done ? "y" : "y not held until the next start");
      if (busy !== pk_busy || done !== pk_done)
        report_error("busy/done changed between T_WIN and T_OUT");
      if (do_start) op_active = 1'b1;
      c = c + 1;
    end
    if (lat_cnt > 0)
      $display("LATENCY operations=%0d min=%0d max=%0d sum=%0d", lat_cnt, lat_min, lat_max, lat_sum);
    tb_finish;
  end
endmodule
