within ;
package NaturalLoop
  "Stage 7b, M3: a natural-circulation loop assembled from Modelica.Fluid (Gate's C7: this file only connects
   library components; every equation is Modelica.Fluid's, Modelica.Media's or Modelica.Thermal's)"

  package LinearWater "Water-like liquid: density linear in T, constant cp, viscosity and conductivity"
    extends Modelica.Media.Incompressible.TableBased(
      mediumName = "LinearWater",
      T_min = Modelica.Units.Conversions.from_degC(0),
      T_max = Modelica.Units.Conversions.from_degC(100),
      TinK = false,
      T0 = 273.15,
      npolDensity = 1,
      npolHeatCapacity = 1,
      npolViscosity = 1,
      npolConductivity = 1,
      npolVaporPressure = 1,
      tableDensity = [0, 1000.0; 100, 970.0],
      tableHeatCapacity = [0, 4180.0; 100, 4180.0],
      tableViscosity = [0, 1.0e-3; 100, 1.0e-3],
      tableConductivity = [0, 0.6; 100, 0.6],
      tableVaporPressure = [0, 611.0; 100, 101325.0]);
  end LinearWater;

  model LaminarPipeFlow "The library's generic pipe flow with its own WallFriction.Laminar chosen (no equation of ours)"
    extends Modelica.Fluid.Pipes.BaseClasses.FlowModels.PartialGenericPipeFlow(
      redeclare package WallFriction = Modelica.Fluid.Pipes.BaseClasses.WallFriction.Laminar,
      pathLengths_internal = pathLengths,
      dp_nominal = 1,
      m_flow_nominal = 1e-3,
      Res_turbulent_internal = 2300*ones(n - 1));
  end LaminarPipeFlow;

  model Loop
    replaceable package Medium = LinearWater;
    parameter Modelica.Units.SI.Length H = 1.0 "Height of each vertical leg";
    parameter Modelica.Units.SI.Length L_h = 1.0 "Length of each horizontal leg";
    parameter Modelica.Units.SI.Diameter D = 0.01 "Inner diameter of every pipe";
    parameter Modelica.Units.SI.Temperature T_wall = Modelica.Units.Conversions.from_degC(20)
      "Wall temperature of the cooled (top) leg";
    parameter Modelica.Units.SI.ThermalConductance G_cool = 20 "Conductance of the cooled leg's wall, whole leg";
    parameter Integer n = 10 "Volumes per pipe";
    parameter Modelica.Units.SI.Temperature T_start = Modelica.Units.Conversions.from_degC(20);
    parameter Modelica.Units.SI.AbsolutePressure p_ref = 1.0e5;

    inner Modelica.Fluid.System system(
      g = 9.81,
      energyDynamics = Modelica.Fluid.Types.Dynamics.FixedInitial,
      massDynamics = Modelica.Fluid.Types.Dynamics.SteadyState,
      // P4 measured (m3/P4/purity*.txt): with FixedInitial mass dynamics the derivative needs a torn nonlinear
      // system of 120 in der(T) (the density's dependence on T), whose answer depended on the evaluation before
      // it - m_flow 1e-3 off after a detour. Steady mass removes that coupling; the steady state is the same.
      momentumDynamics = Modelica.Fluid.Types.Dynamics.SteadyState,
      T_start = T_start,
      p_start = p_ref,
      m_flow_start = 0);

    Modelica.Fluid.Pipes.DynamicPipe heater(redeclare package Medium = Medium,
      length = L_h, diameter = D, height_ab = 0, nNodes = n,
      modelStructure = Modelica.Fluid.Types.ModelStructure.a_vb,
      redeclare model FlowModel = LaminarPipeFlow,
      use_HeatTransfer = true,
      redeclare model HeatTransfer = Modelica.Fluid.Pipes.BaseClasses.HeatTransfer.IdealFlowHeatTransfer,
      T_start = T_start, p_a_start = p_ref, p_b_start = p_ref);
    Modelica.Fluid.Pipes.DynamicPipe riser(redeclare package Medium = Medium,
      length = H, diameter = D, height_ab = H, nNodes = n,
      modelStructure = Modelica.Fluid.Types.ModelStructure.a_vb,
      redeclare model FlowModel = LaminarPipeFlow,
      T_start = T_start, p_a_start = p_ref, p_b_start = p_ref);
    Modelica.Fluid.Pipes.DynamicPipe cooler(redeclare package Medium = Medium,
      length = L_h, diameter = D, height_ab = 0, nNodes = n,
      modelStructure = Modelica.Fluid.Types.ModelStructure.a_vb,
      redeclare model FlowModel = LaminarPipeFlow,
      use_HeatTransfer = true,
      redeclare model HeatTransfer = Modelica.Fluid.Pipes.BaseClasses.HeatTransfer.IdealFlowHeatTransfer,
      T_start = T_start, p_a_start = p_ref, p_b_start = p_ref);
    Modelica.Fluid.Pipes.DynamicPipe downcomer(redeclare package Medium = Medium,
      length = H, diameter = D, height_ab = -H, nNodes = n,
      modelStructure = Modelica.Fluid.Types.ModelStructure.a_vb,
      redeclare model FlowModel = LaminarPipeFlow,
      T_start = T_start, p_a_start = p_ref, p_b_start = p_ref);

    Modelica.Fluid.Sources.Boundary_pT reference(redeclare package Medium = Medium,
      p = p_ref, T = T_start, nPorts = 1) "The loop's pressure reference (an expansion connection)";

    Modelica.Thermal.HeatTransfer.Sources.PrescribedHeatFlow heat[n];
    Modelica.Blocks.Interfaces.RealInput Q_heat(unit = "W", start = 0)
      "Heat put into the heated (bottom) leg - from outside the FMU (another domain of the study)";
    Modelica.Blocks.Math.Gain q_node(k = 1/n) "The heat shared evenly over the heated leg's volumes";
    Modelica.Thermal.HeatTransfer.Components.ThermalConductor wall[n](each G = G_cool/n);
    Modelica.Thermal.HeatTransfer.Sources.FixedTemperature sink[n](each T = T_wall);

    // What the model publishes: the ports the block will read, its own energy balance among them
    Modelica.Blocks.Interfaces.RealOutput m_flow(unit = "kg/s") "Circulation rate, at the riser's inlet";
    Modelica.Blocks.Interfaces.RealOutput T_hot(unit = "K") "Temperature at the heated leg's outlet";
    Modelica.Blocks.Interfaces.RealOutput T_cold(unit = "K") "Temperature at the cooled leg's outlet";
    Modelica.Blocks.Interfaces.RealOutput Q_in(unit = "W") "Heat into the heated leg";
    Modelica.Blocks.Interfaces.RealOutput Q_out(unit = "W") "Heat out of the cooled leg";
    Modelica.Blocks.Interfaces.RealOutput U(unit = "J") "Internal energy held by the four pipes";
    Modelica.Blocks.Interfaces.RealOutput H_ref(unit = "W") "Enthalpy flow into the loop from its pressure reference";
  equation
    connect(heater.port_b, riser.port_a);
    connect(riser.port_b, cooler.port_a);
    connect(cooler.port_b, downcomer.port_a);
    connect(downcomer.port_b, heater.port_a);
    connect(Q_heat, q_node.u);
    connect(reference.ports[1], downcomer.port_b);
    for i in 1:n loop
      connect(q_node.y, heat[i].Q_flow);
      connect(heat[i].port, heater.heatPorts[i]);
      connect(cooler.heatPorts[i], wall[i].port_a);
      connect(wall[i].port_b, sink[i].port);
    end for;
    m_flow = riser.port_a.m_flow;
    T_hot = heater.mediums[n].T;
    T_cold = cooler.mediums[n].T;
    Q_in = sum(heat[i].Q_flow for i in 1:n);
    Q_out = sum(wall[i].Q_flow for i in 1:n);
    U = sum(heater.Us) + sum(riser.Us) + sum(cooler.Us) + sum(downcomer.Us);
    H_ref = -reference.ports[1].m_flow*actualStream(reference.ports[1].h_outflow);
  end Loop;

  model LoopWater "The same loop with the library's IF97 water (stage 7b, M3: the second case, Gate's ruling 19)"
    extends Loop(redeclare package Medium = Modelica.Media.Water.StandardWater,
      system(massDynamics = Modelica.Fluid.Types.Dynamics.FixedInitial));
    // The library refuses steady mass with dynamic energy for a medium that is not single-state (IF97 water is
    // compressible): "Bad combination of dynamics options and Medium not conserving mass if fluidVolumes are
    // fixed" (Modelica.Fluid.Interfaces, measured 16 Oct) - so this case keeps the mass dynamics.
  end LoopWater;
end NaturalLoop;
