"""Scenario-based examples for public command help."""

EXAMPLES = {
    "live": """Examples
  # 1. Watch the machine interactively.
  #    Sample every 2 seconds; keep 5 minutes of chart history.
  xmon --interval 2 --window 5m

  # 2. Record host metrics without a dashboard.
  #    Collect 300 samples (about 10 minutes), then stop.
  #    The .gz suffix enables compression.
  xmon --headless --collect cpu,memory,system,disk,network,filesystem,pressure --interval 2 --count 300 --save host.jsonl.gz

  # 3. View that recording afterwards; no live collection is needed.
  #    Replay CPU, memory, disk and network in terminal panels:
  xmon replay host.jsonl.gz --panels cpu,memory,disk,network
  #    Or export a standalone HTML file and open it in a browser.
  #    HTML also offers recorded fields without panels, such as IOPS/PSI.
  xmon export host.jsonl.gz -o host-report.html

  # 4. Keep a recording while watching the GPU/RDMA dashboard.
  #    The top panel shows a read-only process table.
  xmon --panels gpu,vram,rdma,top --save gpu-run.jsonl.gz
  #    Tensor activity uses the default DCGM profiling collection.
  xmon --panels tensor
  #    Leave GPU hardware counters for Nsight Systems or Nsight Compute.
  xmon --no-gpu-advanced

  # 5. Choose extra background collectors when investigating a problem.
  #    First list available groups:
  xmon --list-collectors
  #    For process CPU/RAM/I/O, replace 1234 and 5678 with existing PIDs.
  #    No --count means collect until Ctrl+C; the recording is finalized.
  xmon --headless --collect processes --pid 1234 --pid 5678 --save tasks.jsonl.gz
  #    For cgroup limits/pressure, replace the path with an existing group.
  xmon --headless --collect cgroup --cgroup /sys/fs/cgroup/example.slice --save cgroup.jsonl.gz

  # More task-specific examples: xmon replay/export/topology --help
  # Add -x to a command when collector diagnostics are needed (stderr).""",
    "replay": """Examples
  # Review a headless host recording using existing terminal panels.
  # Replay reads the file and does not access the machine's hardware.
  xmon replay host.jsonl.gz --panels cpu,memory,disk,network

  # Review a long run faster, with 5 minutes visible in each chart.
  # --speed 10 changes playback speed; it does not change recorded values.
  xmon replay host.jsonl.gz --speed 10 --window 5m

  # Use plain text when an interactive terminal is unavailable.
  # Quote paths containing spaces.
  xmon replay "run with spaces.jsonl.gz" --plain

  # Fields without terminal panels can be viewed via xmon export --help.""",
    "export": """Examples
  # Turn the headless recording into an offline, standalone HTML report.
  # Open host-report.html in a browser; select metrics and time ranges.
  # Includes recorded IOPS/PSI/cgroup fields without terminal panels.
  xmon export host.jsonl.gz -o host-report.html

  # For NMON Visualizer or external analysis, export NMON JSON instead.
  # Input may be plain .jsonl or compressed .jsonl.gz.
  xmon export host.jsonl.gz --format nmon -o host-report.json""",
    "topology": """Examples
  # Inspect observed PCI, PF/VF, port and network-device associations.
  xmon topology

  # Also query current firmware configuration with mlxconfig.
  # This reads configuration; it does not change device settings.
  # -x enables diagnostics on stderr if associations need investigation.
  xmon topology --probe -x""",
}
