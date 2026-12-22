import sys; sys.path.insert(0, sys.argv[1] + "/kit/tools"); import cfg
c = cfg.load(sys.argv[1] + "/configs/mvscur1.yaml")
print(";".join(f"{t}|{f}" for t, f in cfg.get(c, "inputs.route_bits")))
