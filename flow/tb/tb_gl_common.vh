// tb_gl_common.vh: the part shared by the testbenches tb_gl_pipe.v, tb_gl_iter.v and tb_gl_trace.v. Included inside the
// testbench module, before the instance `dut` (it declares the clock).
//
// One clock of CLK_PERIOD_NS (an integer number of ns, divisible by 10). Every cycle starts at a rising edge and has
// three fixed points, which follow the timing constraints of the hardening (flow/sdc/unit.sdc):
//   T_WIN  = 10 % of the period   the power window starts or ends here (between the clock edge and the inputs)
//   T_IN   = 20 % of the period   the inputs change (the SDC's input delay)
//   T_OUT  = 80 % of the period   the outputs are sampled and checked (period minus the SDC's output delay)
// Plusargs: +SEQ=<record file> +NREC=<records> +NCHK=<results that must be checked> [+DUMP=<VCD file or FIFO>]
// With +DUMP the waveform of the unit (all levels) is written from the start of the power window; the toggle counter
// (flow/tools/vcd_toggles) stops counting at the window end, whose time this testbench prints (WINDOW_END).
// Defines: CLK_PERIOD_NS, MAXREC, SDF_ANNOTATE (the Icarus SDF of the routed netlist; absent for an RTL run),
// GL_FF_INIT (gate-level runs: include gl_ff_init.vh, the initial values of the flip-flops; plusarg +FFINIT=0|1).
  localparam integer P_NS  = `CLK_PERIOD_NS;
  localparam integer T_WIN = P_NS / 10;
  localparam integer T_IN  = P_NS / 5;
  localparam integer T_OUT = P_NS - P_NS / 5;
  localparam integer RESET_EDGES = 4;          // rising edges with rst_n = 0 before the first record

  reg clk = 1'b0;
  always #(P_NS / 2.0) clk = ~clk;

  reg [8*1024-1:0] seq_file, dump_file;
  integer nrec, nchk_expected;
  reg     dump_on;
  integer errors, checked, cycles;
  integer win_c0, win_c1, win_ops, win_sets;
  reg     in_window, win_seen;

  // Gate-level runs: every flip-flop gets a defined value before the first clock edge (flow/ffinit.py explains why);
  // +FFINIT=0 or 1 chooses one of two complementary patterns.
`ifdef GL_FF_INIT
`include "gl_ff_init.vh"
  integer ff_pat;
  initial begin
    if (!$value$plusargs("FFINIT=%d", ff_pat)) ff_pat = 0;
    if (ff_pat != 0) gl_ff_force1; else gl_ff_force0;
    $display("FFINIT: %0d flip-flops start from pattern %0d", GL_FF_COUNT, ff_pat != 0);
    @(posedge clk);
    #(T_WIN / 2.0);
    gl_ff_release;
  end
`endif

  task tb_setup;
    begin
      errors = 0; checked = 0; cycles = 0;
      win_c0 = -1; win_c1 = -1; win_ops = 0; win_sets = 0; in_window = 1'b0; win_seen = 1'b0;
      if (P_NS % 10 != 0) begin $display("FAIL: CLK_PERIOD_NS must be divisible by 10"); $finish_and_return(1); end
      if (!$value$plusargs("SEQ=%s", seq_file)) begin $display("FAIL: no +SEQ"); $finish_and_return(1); end
      if (!$value$plusargs("NREC=%d", nrec)) begin $display("FAIL: no +NREC"); $finish_and_return(1); end
      if (!$value$plusargs("NCHK=%d", nchk_expected)) begin $display("FAIL: no +NCHK"); $finish_and_return(1); end
      if (nrec < 1 || nrec > `MAXREC) begin $display("FAIL: NREC %0d outside 1 .. %0d", nrec, `MAXREC); $finish_and_return(1); end
      dump_on = $value$plusargs("DUMP=%s", dump_file);
`ifdef SDF_ANNOTATE
      $sdf_annotate(`SDF_ANNOTATE, dut);
      $display("SDF: annotated %s onto dut", `SDF_ANNOTATE);
`endif
      $display("TB: clock %0d ns, inputs at +%0d ns, outputs checked at +%0d ns, %0d records", P_NS, T_IN, T_OUT, nrec);
    end
  endtask

  // called at T_WIN of the cycle in which a record with the mark is applied
  task window_start;
    begin
      if (win_seen) begin errors = errors + 1; $display("ERROR: second window start"); end
      win_seen = 1'b1; in_window = 1'b1; win_c0 = cycles;
      if (dump_on) begin
        $dumpfile(dump_file);
        $dumpvars(0, dut);
      end
      $display("WINDOW_START cycle=%0d t_ps=%0d", cycles, $time * 1000);
    end
  endtask

  task window_end;
    begin
      if (!in_window) begin errors = errors + 1; $display("ERROR: window end without a start"); end
      in_window = 1'b0; win_c1 = cycles;
      $display("WINDOW_END cycle=%0d t_ps=%0d cycles=%0d ops=%0d sets=%0d", cycles, $time * 1000, win_c1 - win_c0,
               win_ops, win_sets);
    end
  endtask

  task tb_finish;
    reg ok;
    begin
      if (in_window) begin errors = errors + 1; $display("ERROR: the window was not closed"); end
      ok = (errors == 0 && checked == nchk_expected);
      if (ok) $display("PASS records=%0d results_checked=%0d cycles=%0d", nrec, checked, cycles + 1);
      else    $display("FAIL errors=%0d results_checked=%0d (expected %0d)", errors, checked, nchk_expected);
      $finish_and_return(ok ? 0 : 1);
    end
  endtask
