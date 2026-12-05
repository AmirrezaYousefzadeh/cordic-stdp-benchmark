`timescale 1ns/1ps
// tb_gl_trace.v: gate-level (and RTL) testbench of the trace update units (y_old, set, decay -> y_new, y_out),
// adapted from tb/tb_trace.v. As there, the testbench is the trace memory: the record file (flow/stim.py) holds, for
// every cycle, the stored trace it presents (y_old, which is the y_new of the cycle before, from the golden model),
// the controls, and the golden model's y_new and y_out, which are checked one cycle later (latency 1), every cycle,
// bit-exact (4-state compare).
// Differences from tb/tb_trace.v: the sequence comes from the record file (the unit's vector file, or the trajectories
// of a power window); the clock period is CLK_PERIOD_NS; inputs change and outputs are sampled at the points of
// tb_gl_common.vh; the routed netlist is annotated with its SDF.
// Record, most significant first: wend, wstart, set, decay, y_old[W+1], y_new[W+1], y_out[FO+1].
// Defines: DUT, W, FO, MAXREC, CLK_PERIOD_NS [, SDF_ANNOTATE].
module tb_gl_trace;
  localparam integer W  = `W;
  localparam integer FO = `FO;
  localparam integer RW = FO + 2 * W + 7;

`include "tb_gl_common.vh"

  reg          rst_n = 1'b0;
  reg  [W:0]   y_old = {(W+1){1'b0}};
  reg          set_i = 1'b0;
  reg          dec_i = 1'b0;
  wire [W:0]   y_new;
  wire [FO:0]  y_out;

  `DUT dut (.clk(clk), .rst_n(rst_n), .y_old(y_old), .set(set_i), .decay(dec_i), .y_new(y_new), .y_out(y_out));

  reg  [RW-1:0] rec [0:`MAXREC-1];
  reg  [RW-1:0] r;
  reg           p_valid, a_valid;       // p_*: applied in the previous cycle (checked now); a_*: applied now
  reg  [W:0]    p_new, a_new, p_old, a_old;
  reg  [FO:0]   p_out, a_out;
  reg           p_set, a_set, p_dec, a_dec;
  integer c, ri;

  initial begin
    tb_setup;
    $readmemh(seq_file, rec, 0, nrec - 1);
    if (^rec[0] === 1'bx || ^rec[nrec-1] === 1'bx) begin
      $display("FAIL: the stimulus file is missing or has fewer than %0d records", nrec);
      $finish_and_return(1);
    end
    a_valid = 1'b0; a_new = 0; a_out = 0; a_old = 0; a_set = 1'b0; a_dec = 1'b0;
    for (c = 0; c < RESET_EDGES - 1 + nrec + 1; c = c + 1) begin
      @(posedge clk);
      cycles = c;
      #(T_WIN);
      ri = c - (RESET_EDGES - 1);
      if (ri >= 0 && ri < nrec) begin
        r = rec[ri];
        if (r[RW-1]) window_end;
        if (r[RW-2]) window_start;
        if (in_window && r[RW-3]) win_sets = win_sets + 1;
        if (in_window && !r[RW-3] && r[RW-4]) win_ops = win_ops + 1;
      end
      #(T_IN - T_WIN);
      p_valid = a_valid; p_new = a_new; p_out = a_out; p_old = a_old; p_set = a_set; p_dec = a_dec;
      if (ri >= 0 && ri < nrec) begin
        rst_n = 1'b1;
        set_i = r[RW-3];
        dec_i = r[RW-4];
        y_old = r[FO+2*W+2:FO+W+2];
        a_valid = 1'b1; a_set = set_i; a_dec = dec_i; a_old = y_old;
        a_new = r[FO+W+1:FO+1];
        a_out = r[FO:0];
      end else begin                     // reset cycles and the last cycle: no update
        set_i = 1'b0;
        dec_i = 1'b0;
        a_valid = 1'b0;
      end
      #(T_OUT - T_IN);
      if (p_valid) begin
        checked = checked + 1;
        if (y_new !== p_new || y_out !== p_out) begin
          errors = errors + 1;
          if (errors <= 10)
            $display("ERROR cycle %0d: set=%b decay=%b y_old=%0d: expected y_new=%0d y_out=%0d, got y_new=%0d y_out=%0d",
                     cycles, p_set, p_dec, p_old, p_new, p_out, y_new, y_out);
        end
      end
    end
    tb_finish;
  end
endmodule
