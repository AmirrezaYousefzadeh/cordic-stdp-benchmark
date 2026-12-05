`timescale 1ns/1ps
// tb_gl_pipe.v: gate-level (and RTL) testbench of the single-cycle and unrolled units (in_valid, n -> out_valid, y),
// adapted from tb/tb_pipe.v. The checks are those of tb/tb_pipe.v, every cycle:
//   - out_valid equals in_valid of LAT cycles earlier (the latency is exactly LAT, nothing is lost or extra);
//   - y equals the golden model's y whenever out_valid = 1 (bit-exact, 4-state compare);
//   - y does not change while out_valid = 0;
//   - during reset in_valid = 1 with random n: no output may appear.
// Differences: the sequence comes from a record file (flow/stim.py: the exhaustive vectors, or the operand stream of a
// power window), one record per cycle; the clock period is CLK_PERIOD_NS; inputs change and outputs are sampled at
// the points of tb_gl_common.vh; the routed netlist is annotated with its SDF.
// Record, most significant first: wend, wstart, in_valid, n[NB], y[FO+1] (y: the expected result of this input).
// Defines: DUT, NB, FO, LAT, MAXREC, CLK_PERIOD_NS [, SDF_ANNOTATE].
module tb_gl_pipe;
  localparam integer NB  = `NB;
  localparam integer FO  = `FO;
  localparam integer LAT = `LAT;
  localparam integer RW  = NB + FO + 4;

`include "tb_gl_common.vh"

  reg           rst_n    = 1'b0;
  reg           in_valid = 1'b1;
  reg  [NB-1:0] n        = {NB{1'b0}};
  wire          out_valid;
  wire [FO:0]   y;

  `DUT dut (.clk(clk), .rst_n(rst_n), .in_valid(in_valid), .n(n), .out_valid(out_valid), .y(y));

  reg  [RW-1:0] rec [0:`MAXREC-1];
  reg  [RW-1:0] r;
  // scoreboard: entry j holds what was applied j cycles ago
  reg           sv [0:LAT];
  reg  [FO:0]   sy [0:LAT];
  reg  [NB-1:0] sn [0:LAT];
  reg  [FO:0]   y_prev;
  reg           hold_on;
  integer c, j, ri, seed;

  task report_error(input [255:0] what);
    begin
      errors = errors + 1;
      if (errors <= 10)
        $display("ERROR cycle %0d: %0s: n=%0d expected out_valid=%b y=%0d, got out_valid=%b y=%0d",
                 cycles, what, sn[LAT], sv[LAT], sy[LAT], out_valid, y);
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
    hold_on = 1'b0;
    y_prev = {(FO+1){1'b0}};
    for (j = 0; j <= LAT; j = j + 1) begin
      sv[j] = 1'b0;
      sy[j] = {(FO+1){1'b0}};
      sn[j] = {NB{1'b0}};
    end
    n = $random(seed);
    for (c = 0; c < RESET_EDGES - 1 + nrec + LAT + 2; c = c + 1) begin
      @(posedge clk);
      cycles = c;
      #(T_WIN);
      ri = c - (RESET_EDGES - 1);
      if (ri >= 0 && ri < nrec) begin
        r = rec[ri];
        if (r[RW-1]) window_end;
        if (r[RW-2]) window_start;
        if (in_window && r[RW-3]) win_ops = win_ops + 1;
      end
      #(T_IN - T_WIN);
      for (j = LAT; j > 0; j = j - 1) begin
        sv[j] = sv[j-1];
        sy[j] = sy[j-1];
        sn[j] = sn[j-1];
      end
      if (ri < 0) begin                  // reset: in_valid = 1 with random n, nothing may come out
        in_valid = 1'b1;
        n = $random(seed);
        sv[0] = 1'b0;
      end else if (ri < nrec) begin
        rst_n = 1'b1;
        in_valid = r[RW-3];
        n = r[FO+NB:FO+1];
        sv[0] = r[RW-3];
        sy[0] = r[FO:0];
      end else begin                     // drain: no input, n held
        in_valid = 1'b0;
        sv[0] = 1'b0;
      end
      sn[0] = n;
      #(T_OUT - T_IN);
      if (out_valid !== sv[LAT])
        report_error("out_valid");
      else if (sv[LAT]) begin
        checked = checked + 1;
        if (y !== sy[LAT]) report_error("y");
      end else if (hold_on && y !== y_prev)
        report_error("y changed while out_valid = 0");
      if (out_valid === 1'b1) hold_on = 1'b1;
      y_prev = y;
    end
    tb_finish;
  end
endmodule
