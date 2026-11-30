## Tailoring Solution Accuracy for Fast Whole-body Model Predictive Control of Legged Robots

Charles Khazoom1 , Seungwoo Hong1 , Matthew Chignoli1 , Elijah Stanger-Jones1 and Sangbae Kim1

Abstract-Thanks to recent advancements in accelerating nonlinear model predictive control (NMPC), it is now feasible to deploy whole-body NMPC at real-time rates for humanoid robots. However, enforcing inequality constraints in real time for such high-dimensional systems remains challenging due to the need for additional iterations. This paper presents an implementation of whole-body NMPC for legged robots that provides low-accuracy solutions to NMPC with general equality and inequality constraints. Instead of aiming for highly accurate optimal solutions, we leverage the alternating direction method of multipliers to rapidly provide low-accuracy solutions to quadratic programming subproblems. Our extensive simulation results indicate that real robots often cannot benefit from highly accurate solutions due to dynamics discretization errors, inertial modeling errors and delays. We incorporate control barrier functions (CBFs) at the initial timestep of the NMPC for the self-collision constraints, resulting in up to a 26-fold reduction in the number of selfcollisions without adding computational burden. The controller is reliably deployed on hardware at 90 Hz for a problem involving 32 timesteps, 2004 variables, and 3768 constraints. The NMPC delivers sufficiently accurate solutions, enabling the MIT Humanoid to plan complex crossed-leg and arm motions that enhance stability when walking and recovering from significant disturbances.

Index Terms-Legged Robots, Whole-Body Motion Planning and Control, Optimization and Optimal Control, Solution Accuracy, Self-Collision Avoidance

## I. INTRODUCTION

L EGGED robots have great potential for applications requiring animal-like mobility, but their high dimensionality, non-linearity, and underactuation make them difficult to control.

Reinforcement learning (RL) policies showed promise in addressing these challenges, partly because they are trained in mature high-fidelity simulators with whole-body dynamics and kinematics. However, RL requires vast amounts of data and cannot easily enforce system constraints.

Non-linear model predictive control (NMPC) is another powerful tool for providing closed-loop stability to constrained non-linear systems. Unlike RL, NMPC uses a model to rapidly design new behaviors via online optimization. Yet, achieving real-time rates for high-dimensional systems like legged robots

Manuscript received: June, 29, 2024; Revised August, 15, 2024; Accepted September, 2, 2024.

This paper was recommended for publication by Editor A. Kheddar upon evaluation of the Associate Editor and Reviewers' comments. This work was supported by Naver Labs, NSERC and FRQNT.

1Authors are with Department of Mechanical Engineering Department, Massachusetts Institute of Technology, 77 Massachusetts Ave, Cambridge, MA, United States ckhaz@mit.edu, sangbae@mit.edu

Digital Object Identifier (DOI): see top of this page.

Fig. 1: Hardware demonstration of the whole-body NMPC on the MIT Humanoid. Top row: walking with emergent arm swing. Bottom row: leg crossing with dynamic self-collision avoidance with right leg fully extended during abrupt halting during lateral walking.

<!-- image -->

[Supplementary video : https://youtu.be/Xmi7AFGhlFc](https://youtu.be/Xmi7AFGhlFc)

is challenging, especially when aiming for highly accurate optimal solutions with inequality constraints. However, real robotic systems may not always benefit from high-accuracy solutions due to modeling errors and delays.

We present an implementation of whole-body NMPC with inequality constraints. Using a suitable solver, we tailor solution accuracy to the computational budget and improve selfcollision avoidance using control barrier functions (CBFs) at the first timestep of the NMPC. We demonstrate our approach through extensive simulation and hardware walking experiments on the MIT Humanoid (Fig. 1).

## A. Multilayered Controller Architectures for Legged Robots

To reduce the computational burden of NMPC for legged robots, the problem is usually broken down into smaller multilayered optimizations that are easier to solve. A common architecture uses MPC with reduced-order models, whose outputs are tracked by an inverse dynamics whole-body controller (WBC) [1], [2]. These simple models enable fast computation, but cannot account for all degrees of freedom and constraints like joint position limits, torque limits and self-collisions, which require holistic whole-body reasoning.

This issue can be partly adressed by reactive WBCs which project desired accelerations on the constraints of a wholebody model. The constraints are typically limited to ones at

1

the acceleration level like friction cone or torque constraints, but non-linear constraints on the robot's configuration can be incorporated via control barrier functions (CBFs) [3], [4]. For instance, exponential CBFs [5] were previously incorporated in a WBC for self-collision avoidance. These reactive WBCs benefit from exact linearization at the current state, resulting in small quadratic programs solvable at high frequency by off-the-shelf solvers. However, they are myopic to the future. Additionally, multilayered architectures can produce conflicts between the reduced-order MPC and the WBC since they use different models, horizons and constraints. Ideally, we would need a single planner that incorporates all the robot's degrees of freedom and constraints and provides real-time solutions for long-horizon tasks. However, incorporating whole-body dynamics, kinematics and arbitrary constraints within a single NMPC controller is still computationally challenging for highdimensional systems.

## B. Solution Methods for Real-Time NMPC of Legged Robots

Various strategies are used to address the computational burden of whole-body NMPC. Common solution methods include sequential quadratic programming (SQP) [6] and differential dynamic programming (DDP) [7], both of which solve a local convex subproblem at each iteration. Solving NMPC to optimality can be prohibitively slow; therefore, only one or a few iterations are typically performed online at each control instant [8]. Furthermore, specialized matrix factorization methods that exploit the temporal structure of the problem (e.g., Riccati recursion), specialized algorithms for analytical derivatives [9]-[11] and parallelization [10], [12] enabled real-time NMPC on hardware for quadrupeds [4], [13]-[15] and humanoids [16], [17].

Despite these advancements, inequality constraints are still hard to enforce in real time for high-dimensional systems since they require additional expensive inner iterations to solve the local subproblems. For instance, interior point solvers [18], [19] require multiple matrix factorizations and active set methods scale poorly with the number of inequalities [6]. Augmented Lagrangian approaches have increased in popularity for handling constraints for QP [19], [20] and trajectory optimization solvers [21], [22]. Yet, even the most advanced implementations of whole-body NMPC for legged robots relax inequality constraints like friction cone, joint limits and self-collisions in the cost function using penalty methods [4], [21], [23]. This technique increases the coupling between cost minimization and constraint satisfaction [24], leading to time-consuming and task-specific tuning. Sleiman et al. [24] proposed an online scheme based on the method of multipliers to handle inequality constraints but can only afford a single update of the decision variables and Lagrange multipliers per control instant [14], [24].

Another augmented Lagrangian technique for solving QP subproblems is the alternating direction method of multipliers (ADMM) [25]. ADMM is a general framework that splits optimization problems into smaller subproblems that are easier to solve and has gained popularity in robotics [26]-[29]. In particular, the operator splitting QP solver OSQP leverages ADMM to handle linear equality and inequality constraints while only requiring a single sparse matrix factorization followed by multiple cheap iterations [30]. Yet, there is currently no demonstration of its applicability for solving the QP subproblems arising in whole-body NMPC of legged robots in real time, even though some SQP implementations using OSQP exist [31], [32] and have been deployed on lowerdimensional robot manipulators [33]. While ADMM may need many iterations to provide high-accuracy solutions, it can rapidly converge to low-accuracy solutions and be warmstarted, making it a practical option for solving very complex NMPC problems in real time.

In this paper, we present a whole-body NMPC formulation and a solver that leverages ADMM to solve the inner QP subproblem of an SQP method with inequality constraints in real time.

## C. Contributions

The main contributions of this paper are threefold. First, we demonstrate the advantages of rapid, low-accuracy QP subproblem solutions obtained from ADMM by benchmarking the impact of solution accuracy on closed-loop performance in the presence of unavoidable inertial modeling errors, dynamics discretization errors, and computation delay.

Second, we enhance the closed-loop feasibility of lowaccuracy solutions by incorporating CBF constraints at the first timestep of the NMPC. These constraints are easier to satisfy due to exact linearization at the measured state, making them independent of the initial guess. This approach enables stricter self-collision avoidance within the NMPC with minimal added complexity while avoiding conflicts that arise in multilayered controllers.

Lastly, we validate our approach through comprehensive hardware experiments on the MIT Humanoid. These experiments demonstrate the emergence of coordinated wholebody movements, including stabilizing arm and crossed-leg motions. The robot reliably respects joint limits, self-collisions and contact constraints while walking and recovering from significant external disturbances.

The paper is organized as follows. Section II presents the NMPC formulation and the SQP method to solve it. Section III presents the simulation analyses. Section IV presents the hardware demonstration on the MIT Humanoid.

## II. CONTROLLER DESIGN

This section presents background on NMPC, details our proposed NMPC formulation, and the solution strategy for solving it in real time.

## A. Background on Non-linear MPC

NMPC closes the loop by continuously solving the nonlinear trajectory optimization problem (1) with horizon N ∈ N

and applying the first control input u0 as the state of the robot evolves:

<!-- formula-not-decoded -->

subject to

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

where X is the set of decision variables composed of the states xk and control inputs uk at stage k ∈ {0, ...N}, ˆx is the measured state, θ is a parameter vector, l(·) is the running cost, lN (·) is the terminal cost, f(·) is the discrete-time dynamics, g(·) and gN (·) are the path equality and inequality constraints.

## B. Whole-body Non-Linear MPC Formulation

1) Decision Variables: The whole-body NMPC solves for the set of decision variables X :

<!-- formula-not-decoded -->

For a robot with nj actuated joints, X includes the robot's configuration q ∈ Rnj +6 , generalized velocity v ∈ Rnj +6 , the joint torques τ ∈ Rnj and the contact forces Fc ∈ R3 for each contact point c ∈ C. The configuration q is composed of the floating base position p ∈ R3 , Euler angle orientation Θ ∈ R3 , and joint position qj ∈ Rnj . The velocity v includes the spatial velocity of the floating base vb ∈ R6 and the joint velocity ˙qj ∈ Rnj .

2) Cost Function: The running cost is given by

<!-- formula-not-decoded -->

where δ· indicates the difference between a variable and its reference, ∥·∥ is the L2-norm, and Wq, Wv, WFc are diagonal weight matrices for the corresponding variable. In the first term of (3), the torso velocity command is nonzero in the forward, lateral and yaw directions, and zero otherwise. The joint velocity command is zero. In the second term of (3), the torso position reference is integrated from the velocity command (constant along the NMPC horizon), with constant height. The joint position command is a fixed standing pose. The reference for Fc,k in the vertical direction is the weight of the robot distributed across the contact points and zero otherwise. For the first timestep, a regularization term ∥τ0 - τprev∥2Wτ0 weighted by diagonal matrix Wτ0 eliminates hardware vibrations by penalizing large deviations between τ0 and the previous torque τprev. The cost function has a least-squares form, and the Hessian of the Lagrangian is approximated using the Gauss-Newton Hessian to reduce solve time [8].

3) Dynamics Constraints: The discrete-time dynamics are described as:

<!-- formula-not-decoded -->

where dtk is the dynamics discretization timestep and B(Θ) maps v to ˙q.

The trajectory is constrained by the inverse dynamics fRNEA(·), efficiently computed with the recursive NewtonEuler algorithm (RNEA):

<!-- formula-not-decoded -->

where Jc ∈ R3×(nj +6) is the Jacobian of contact point c. The RNEA algorithm and its derivatives are computationally cheaper to compute than the forward dynamics, and can advantageously increase the sparsity of the NMPC [10]. The wrench on the floating base is zeroed, and τk corresponds to the last nj rows in (5). The acceleration ˙vk is computed from finite differences:

<!-- formula-not-decoded -->

4) Contact and Swing Constraints: The NMPC takes as input a contact sequence γc,k ∈ {0, 1} for each contact point c and stage k, where γc,k = 1 in contact and γc,k = 0 in swing. Contact forces are constrained to 03×1 in swing and to the friction cone in stance:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

where Fc,x,k and Fc,y,k are the world-frame tangential forces in the forward and lateral directions. The multiplication by (1 - γc,k) and γc,k respectively deactivates the constraints in stance and swing without removing them from the problem at runtime. This keeps the sparsity structure of the QP subproblems fixed, which facilitates warmstart and avoids repeating expensive symbolic factorizations.

The heights of the contact points fc,z(qk) are constrained to follow a reference height zc,k:

<!-- formula-not-decoded -->

Similarly, the tangential velocity of the contact points is zeroed in stance:

<!-- formula-not-decoded -->

where Jc,xy,k maps ˙qk to the velocity tangent to the ground. We use the adaptive segmentation algorithm detailed in [34] to segment each γc,k and dtk such that the predicted gait events (transitions from stance to swing and from swing to stance) match the predicted gait along the prediction horizon.

5) Box and Kinematic Inequality Constraints: Simple box constraints are applied to qj, ˙qj, and τ to respect joint position, velocity and torque limits. To avoid self-collisions, non-linear kinematic inequality constraints are enforced:

<!-- formula-not-decoded -->

Equation (11) can be simple distance constraints that prevent the right foot from crossing a virtual plane attached to the left foot (Fig. 2a), or the signed-distance functions between spheres (Fig. 2b). We used the former in Section III to simplify analysis and the latter on the real robot to plan more complex motions with crossed legs.

Fig. 2: Two self-collision models. a) the simple collision model constrains the right foot to a minimum distance from a plane attached to the left foot. b) the complex collision model composed of 19 pairs of spheres. Each blue line corresponds to a distance constraint between a pair of spheres.

<!-- image -->

<!-- image -->

6) Control Barrier Functions: The self-collision constraints (11) are highly non-linear and challenging to satisfy with less than one-centimeter accuracy when the robot experiences significant disturbances, especially in the real-time setting where a single SQP iteration is performed at each control instant. Another option to strictly enforce (11) is to use exponential CBFs [3], [5], [35], which constrain ˙v to ensure future satisfaction of (11). The CBF constraint is

<!-- formula-not-decoded -->

where Jh(q) is the Jacobian of h(q) with respect to q, and α1, α2 are scalars that bound the time-response of h(q). This constraint has proven effective for reactive self-collision avoidance in humanoid robots [5] and relates to the CBF-QP safety filter [36].

When applied at the first timestep, (12) is evaluated at the measured state, making it linear and independent of the initial guess. These properties make it less susceptible to solver inaccuracies arising from performing a single SQP iteration and early termination of the ADMM QP solver. Thus, we apply (12) at the first timestep and (11) at the remaining timesteps. The former is more conservative but easier to solve, while the latter allows for planning more complex motions.

## C. Solution Method

The NMPC formulation is solved with a custom generalpurpose solver that exploits sparsity. Alternatively, a solver tailored for optimal control, as in [33] could be used by defining xk = [qk, vk]⊤ and uk = [τk, {Fc,k}∀c∈C, vk+1]⊤, and recasting the problem into the form of (1).

The NMPC is expressed in the form of the general nonlinear program (13)

<!-- formula-not-decoded -->

where z is the decision variable vector, θ is the parameter vector, C(·) is the cost function, G(·) is the vector of constraints with lower and upper bounds L(·) and U(·).

One SQP step with the Gauss-Newton Hessian approximation consists in solving the following local QP subproblem at each iteration i:

<!-- formula-not-decoded -->

where di is the step direction, ∇zC ⊤ is the gradient of C(·) with respect to z, ∇zG is the Jacobian of G(·), and ∇2z C is the Hessian of the quadratic cost C(·) and corresponds to the Gauss-Newton Hessian. The solution is updated as follows:

<!-- formula-not-decoded -->

where βi is obtained from a linesearch algorithm.

Solving (14) is the most computationally expensive step, especially when inequality constraints are present. In this work, we solve (14) using the ADMM algorithm from the QP solver OSQP [30], which provides low-accuracy solutions within a few cheap iterations and can easily be wamstarted. This allows to tailor the solution accuracy to the computational budget by running a small but fixed number of iterations at high rates.

## D. Implementation Details

The controller architecture for the MIT Humanoid is composed of the NMPC, whose trajectories are interpolated at 1 kHz and fed in the motor-level PD controller running at 20 kHz.

1) The MIT Humanoid: The MIT Humanoid [37] stands 1.04 m tall and weighs 24 kg. It has 24 degrees of freedom, and each leg and arm have five and four actuated joints, respectively (nj = 18). The feet don't have ankle roll, making dynamic locomotion necessary since there is no support polygon when in single-leg stance. A parallel belt transmission actuates the knee and ankle joints. This couples the knee and ankle but allows the motors to be closer to the torso. All computations run on an onboard UP Xtreme i12 computer with a Core i7-1270PE CPU.

2) NMPC Implementation for the MIT Humanoid: The robot's spinning rotors can contribute significantly to its dynamics and are therefore included in the dynamics model. The particularly challenging effects of the coupled knee and ankle rotors are handled via the constraint embedding-based algorithms [38] implemented in [39]. The NMPC formulation uses two contact points per foot, i.e. C = {Right Heel, Right Toe, Left Heel, Left Toe}. The gait sequence is specified individually for each contact point to enable smoother heel-to-toe and toe-to-heel gaits. Because the MIT Humanoid has been designed for high-power jumping tasks [37], walking tasks are not torque-limited. Thus, the joint torque box constraint and the last nj rows of constraint (5) are only applied for the first two timesteps to reduce the computation time. The constraints and derivatives required by (14) are computed using CasADi's automatic differentiation and codegeneration tools [31].

We run a single SQP iteration at every control instant, utilizing the previous unshifted solution as an initial guess.

The inner OSQP solver runs a fixed number of iterations. This allows to update solutions at deterministic rates and facilitates prediction delay compensation, which is performed by linearly interpolating the solved trajectory forward in time. The default sparse QDLDL linear solver is used to efficiently exploit the problem's temporal sparsity and the robot's kinematics and dynamics sparsity. To reduce hardware vibrations and avoid additional time-consuming matrix factorizations, the adaptive\_rho option in OSQP is disabled. The linesearch algorithm from [4] is used as it also helped reduce vibrations on hardware.

The whole-body NMPC is implemented in C++ and runs at 90-200 Hz on the robot's computer, depending on the formulation used. All NMPC computations run on a single thread, as opposed to most other whole-body NMPC implementations relying on multithreading to reduce computation time [4], [10], [12], [16], [17].

3) Low-level Control: The joint positions, velocities and torques solved by the NMPC are interpolated at 1 kHz. The resulting feedforward torque τff, position and velocity setpoints qdes, ˙qdes are fed in the motor-level controller, where the commanded motor torque τm is computed by the following PD control law at 20 kHz:

<!-- formula-not-decoded -->

The matrices Kp and Kd are diagonal matrices with elements set to 50 N·m/rad and 2 N·m·s/rad, respectively.

4) State Estimation: A linear Kalman filter fuses contact state estimates, joint encoders and accelerometer measurements to estimate the linear velocity of the torso, as in [40]. The contact states of the heels and toes are assumed to match the pre-specified gait. This strategy was sufficient to walk stably on uneven terrain as shown in Section IV.

## III. SIMULATION EXPERIMENTS

The simulations aim to assess the effect of the solution accuracy of the QP subproblem (14) on closed-loop performance considering three sources of error: inertial errors, dynamics discretization errors, and computation delay. We also evaluate the impact of CBFs on self-collision avoidance.

## A. Experimental Setup

The NMPC uses an approximate contact model with coarse dynamics integration timesteps, but is evaluated in a custom high-fidelity simulator [41]. This simulator enforces contact complementarity constraints, friction cone, and actuator torque-speed limits with a fine timestep of 0.5 ms.

To evaluate a controller's closed-loop performance, we conduct large-scale simulations comprising 500 individual runs, each lasting 6 seconds. During each simulation, the robot is initialized in the same standing pose. It starts walking while subjected to a constant velocity command vcmd = [vx,cmd, vy,cmd, ωz,cmd] ∈ [-3, 3] m/s × [0, 2] m/s × [0, 5] rad/s, where vx,cmd, vy,cmd, and ωz,cmd are the forward, lateral, and turning velocity commands, respectively. A simulation is deemed successful if the robot avoids falling and satisfies the simple self-collision constraints (Fig. 2a)

throughout the entire duration. Every controller experiences the same set of 500 velocity commands selected randomly.

We repeat all 500 simulations for different levels of solution accuracy, inertial modeling errors and dynamics discretization errors. Solution accuracy is progressively improved by varying the number of ADMM iterations at termination from 20 to 200 iterations. The inertial modeling errors are introduced in the simulated robot by randomly varying the mass, center of mass location and moments of inertia of each link by ±10, 20, 30 and 40%. Dynamics discretization errors are introduced in the NMPC by increasing the integration timestep dt from 20 ms to 50 ms while keeping a constant time horizon of 0.8 s. A larger dt reduces the number of decision variables and solve times at the expense of reduced model fidelity. The simulations are performed in parallel using the MIT Supercloud High Performance Computing cluster [42]. Finally, we add the CBFs and compare their effect for dt = 25 ms.

For each controller tested, we analyse the number of successful simulations, normalized by the maximum number of successes obtained by the most successful controller (i.e. 255 successes for dt = 20 ms at 150 ADMM iterations, without inertial modeling error).

## B. Effect of Inertial Modeling Errors

Fig. 3 shows the number of successful simulations against the number of ADMM iterations for increasing inertial modeling errors, for dt = 25 ms. The number of successes increases with the number of ADMM iterations.

However, inertial modeling errors render higher-accuracy solutions less effective. We computed the difference between the number of successes at 20 ADMM iterations and the maximum number of successes for each level of inertial model randomization in Fig. 3. This assesses the potential success improvement obtainable by increasing solution accuracy when computation delay is neglected. The potential for success improvement respectively reduces from 51% to 46, 32, 27 and 21% for inertial errors of ± 0, 10, 20, 30 and 40%, indicating that the real MIT Humanoid may not benefit significantly from higher solution accuracy. These effects should be more pronounced on hardware, since our simulator does not model foot rolling contact, backlash, transmission compliance, sensor noise, or low-level current control.

Fig. 3: Normalized number of successes for increasing ADMM iterations and inertial modeling errors without CBFs and computation delay for dt = 25 ms. The potential success improvement decreases as the inertia randomization increases (i.e., 51, 46, 32, 27 and 21%, respectively).

<!-- image -->

## C. Effect of Dynamics Discretization Error

Fig. 4 shows the normalized number of successful simulations against the number of ADMM iterations for increasing discretization timesteps. Between 20 to 40 iterations, the controllers with dt ∈ {20, 25, 30} ms perform identically, and it takes many more iterations for dt = 20 ms to outperform the coarser timesteps.

The potential success improvement respectively decreases from 67% to 51, 41, 18, 7 and 1% as timesteps increase from 20 ms to 25, 30, 35, 40 and 50 ms, indicating that models with larger discretization errors, typically used for real-time NMPC, may not benefit as much from increased solution accuracy when used in a high-fidelity simulator and on hardware. For instance, the controller with dt = 50 ms does not benefit from running more than 20 ADMM iterations. Despite being the least successful, it made the real robot walk at up to 0.8 m/s.

Fig. 4: Normalized number of successes for increasing ADMM iterations and integration timestep without CBFs and computation delay. The potential success improvement decreases as the integration timestep increases (i.e., 67, 51, 41, 18, 7 and 1%, respectively).

<!-- image -->

## D. Effect of Computation Delay

Even though controllers with accurate models benefit the most from accurate solutions, the longer computation times offset these benefits. Fig. 5 illustrates the impact of delay on the number of successes for timesteps of dt ∈ {20, 25} ms. The formulation with dt = 20 ms is too slow for real-time use due to its longer horizon (N = 54). The delay renders higher accuracy solutions ineffective despite using prediction delay compensation. Conversely, for dt = 25 ms and above, the computation time is sufficiently short to benefit from increased ADMM iterations. Specifically, for dt = 25 ms, the number of successes increases from 20 to 30 ADMM iterations but declines beyond that point.

Surprisingly, the number of successes is 17% higher with delay for 30 ADMM iterations. We found that the low-level PD control law (16) becomes more effective under delay when paired with the prediction delay compensation strategy. Without delay, the feedback terms have minimal impact, because the setpoints from the frequently updated trajectory remain close to the current state. In contrast, with delay, the interpolation strategy causes the setpoints to be farther from the current state, thereby enhancing the feedback effect.

We also investigated the effect of a second SQP iteration for dt = 25 ms. Without delay, the number of successes increased by 13% at 30 ADMM iterations. However, delay makes the second SQP iteration ineffective, as success dropped to 0.02.

Fig. 5: Normalized number of successes for increasing ADMM iterations with and without computation delay for dt ∈ {20, 25} ms.

<!-- image -->

## E. Effect of Control Barrier Functions

Fig. 6 illustrates the number of successes (a), falls (b), and self-collisions (c) for dt = 25 ms, with and without CBFs. Without CBFs, the solutions from ADMM yield a small number of falls within 12% of the minimum number of falls at 20 iterations, but the number of collisions reduces by 4.3 times from 20 to 200 iterations.

The CBF constraints at the first timestep are independent of the initial guess and, therefore, easier to satisfy. As a result, they almost eliminate the self-collisions, regardless of the number of ADMM iterations. The number of falls increases by up to 10% since CBFs prevent infeasible motions such as penetrating legs. Overall, the number of successes doubles at 20 ADMM iterations and matches the success level obtained at 100 iterations without CBFs.

<!-- image -->

ADMM Iterations

Fig. 6: Effect of the CBFs on a) the normalized number of successes, b) the number of falls and c) the number of self-collisions for dt = 25 ms.

We further illustrate the effect of CBFs in a lateral push experiment, where the robot recovers from a leftward force applied to the torso while the left leg is in stance and the right leg is in swing. This scenario is challenging because the right swing leg must step as close as possible to the left stance leg without colliding to avoid falling. Fig. 7 shows the distance constraint between the feet for different strategies: ADMM without CBFs, ADMM with CBFs, and the relaxedbarrier penalty method from [4] for a disturbance applied at 0.35 s. For ADMM without CBFs, the distance constraint is violated by 3.7 cm at 0.45 s. However, sufficient SQP iterations allow the robot to recover with feasible narrow stepping that minimizes lateral torso velocity after 2 s. The penalty method achieves lower constraint violation (1.6 cm), but couples cost minimization and constraint satisfaction, leading to suboptimal wider steps after 1.5 s. Our approach, which combines ADMM and CBFs, maintains strict constraint satisfaction without altering the optimal narrow stepping behavior after recovery.

Fig. 7: Distance constraint between the feet for a lateral push recovery simulation. Our proposed approach (ADMM with CBF) is compared against ADMM without CBFs and the relaxed-barrier penalty method [4]. The disturbance is applied at 0.35 sec.

<!-- image -->

## IV. HARDWARE EXPERIMENTS

The hardware results are best captured in the supplementary video linked in Fig. 1. The NMPC allows the MIT Humanoid to holistically reason about all degrees of freedom while respecting joint limits and self-collision constraints with sufficient accuracy. This enables the robot to coordinate its arm and leg motions to dynamically balance when walking, stopping, and recovering from significant disturbances (Fig. 1). In practice, joint position limits are always respected, allowing the robot to walk stably with its knees fully extended. With the sphere-based collision model from Fig. 2b and CBFs, the robot reliably plans complex crossed-leg motions that enhance stability in challenging push recovery, abrupt halting, or fast turning scenarios.

The different NMPC formulations transfer seamlessly to hardware. Table I shows the solve times of four NMPC formulations extensively tested on hardware with 20 ADMM iterations. The full collision model (Fig. 2b) and the CBFs only increases solve times by 9% and 2.7%, respectively. Note that the standard deviations are low due to the fixed number of iterations. The formulation with dt = 50 ms is the fastest one that remains stable on hardware and can walk at up to 0.8 m/s at a 200 Hz update rate. The formulation with dt = 25 ms is the most successful controller (Fig. 4) that is still fast enough for online use (90 Hz). It can walk at speeds of up to 1.1 m/s on hardware and is much more resistant to push recoveries and rough terrain.

## V. CONCLUSION AND OUTLOOK

This paper presented an implementation of whole-body NMPC that plans trajectories for all the degrees of freedom of the MIT Humanoid in real time. Our simulation results suggest that real robots may not benefit from high-accuracy solutions due to unavoidable inertial modeling errors, dynamics discretization errors and computation delay. Instead of seeking high accuracy, we leverage ADMM's ability to provide reliable, low-accuracy QP subproblem solutions at a high frequency and show their adequacy through extensive hardware experiments. Furthermore, we use CBFs at the first timestep of the NMPC to enhance the closed-loop feasibility of self-collision constraints with minimal added computational burden. With our approach, the MIT Humanoid reliably walks and responds to significant disturbances with holistic wholebody reasoning while respecting contact constraints, joint limits, and self-collisions. This allows the robot to execute arm and crossed-leg motions that enhance stability.

TABLE I: Computation Time Breakdown on the MIT Humanoid's Computer for 20 ADMM Iterations While Walking

|   NMPC Formulation - dt (ms) | NMPC Formulation - Collision Model   |   Computation Time (ms) - QP Data |   Computation Time (ms) - QP Step |   Computation Time (ms) - Linesearch | Computation Time (ms) - Total mean (std)   |
|------------------------------|--------------------------------------|-----------------------------------|-----------------------------------|--------------------------------------|--------------------------------------------|
|                           50 | Simple                               |                               0.9 |                               3.3 |                                 0.13 | 4.3 (0.2)                                  |
|                           50 | Full                                 |                               1.0 |                               3.5 |                                 0.15 | 4.7 (0.2)                                  |
|                           25 | Full                                 |                               2.8 |                               7.8 |                                  0.4 | 11.0 (0.2)                                 |
|                           25 | Full + CBF                           |                               2.9 |                               7.9 |                                  0.5 | 11.3 (0.2)                                 |

Despite its reliability, our approach cannot guarantee stability or feasibility of the solution. Additionally, the controller follows a fixed contact sequence. This makes the robot vulnerable to large pushes applied at the beginning of a swing phase, where the time until the next foot touchdown is maximal. Finally, the most successful controllers in simulation are still too slow for hardware deployment. Our solver can be accelerated by state-of-the-art advancements such as analytical derivatives [9], parallelization [10], and Riccati factorizations [33].

## ACKNOWLEDGMENTS

We thank Andrew SaLoutos, Hongmin Kim and David Nguyen for continuously robustifying the MIT Humanoid hardware.

## REFERENCES

- [1] A. Herdt, H. Diedam, P.-B. Wieber, D. Dimitrov, K. Mombaur, and M. Diehl, "Online Walking Motion Generation with Automatic Footstep Placement," Advanced Robotics, vol. 24, no. 5-6, pp. 719-737, Jan. 2010, ISSN: 0169-1864. DOI: 10.1163/016918610X493552.
- [2] D. Kim, J. Di Carlo, B. Katz, G. Bledt, and S. Kim, "Highly Dynamic Quadruped Locomotion via Whole-Body Impulse Control and Model Predictive Control," arXiv:1909.06586 [cs], Sep. 2019. arXiv: 1909. 06586 [cs].
- [3] R. Grandia, A. J. Taylor, A. D. Ames, and M. Hutter, "MultiLayered Safety for Legged Robots via Control Barrier Functions and Model Predictive Control," in 2021 IEEE International Conference on Robotics and Automation (ICRA), May 2021, pp. 8352-8358. DOI: 10.1109/ICRA48506.2021.9561510.
- [4] R. Grandia, F. Jenelten, S. Yang, F. Farshidian, and M. Hutter, "Perceptive Locomotion Through Nonlinear Model-Predictive Control," IEEE Transactions on Robotics, pp. 1-20, 2023, ISSN: 1941-0468. DOI: 10. 1109/TRO.2023.3275384.
- [5] C. Khazoom, D. Gonzalez-Diaz, Y. Ding, and S. Kim, Humanoid SelfCollision Avoidance Using Whole-Body Control with Control Barrier Functions, Nov. 2022. DOI: 10.48550/arXiv.2207.00692. arXiv: 2207. 00692 [cs].
- [6] J. Nocedal and S. J. Wright, Numerical Optimization (Springer Series in Operations Research), 2nd ed. New York: Springer, 2006, ISBN: 978-0-387-30303-1.

- [7] B. D. MAYNE, "A Second-order Gradient Method for Determining Optimal Trajectories of Non-linear Discrete-time Systems," International Journal of Control, vol. 3, no. 1, pp. 85-95, Jan. 1966, ISSN: 0020-7179. DOI: 10.1080/00207176608921369.
- [8] M. Diehl, H. G. Bock, and J. P. Schl¨oder, "A Real-Time Iteration Scheme for Nonlinear Optimization in Optimal Feedback Control," SIAM Journal on Control and Optimization, vol. 43, no. 5, pp. 1714-1736, Jan. 2005, ISSN: 0363-0129, 1095-7138. DOI: 10.1137/ S0363012902400713.
- [9] J. Carpentier and N. Mansard, "Analytical Derivatives of Rigid Body Dynamics Algorithms," in Robotics: Science and Systems XIV, Robotics: Science and Systems Foundation, Jun. 2018, ISBN: 978-0-9923747-4-7. DOI: 10.15607/RSS.2018.XIV.038.
- [10] S. Katayama and T. Ohtsuka, "Efficient solution method based on inverse dynamics for optimal control problems of rigid body systems," in 2021 IEEE International Conference on Robotics and Automation (ICRA), May 2021, pp. 2070-2076. DOI: 10.1109/ICRA48506.2021. 9561109.
- [11] S. Katayama, M. Murooka, and Y. Tazaki, "Model predictive control of legged and humanoid robots: Models and algorithms," Advanced Robotics, vol. 37, no. 5, pp. 298-315, Mar. 2023, ISSN: 0169-1864. DOI: 10.1080/01691864.2023.2168134.
- [12] W. Jallet, E. Dantec, E. Arlaud, J. Carpentier, and N. Mansard, Parallel and Proximal Linear-Quadratic Methods for Real-Time Constrained Model-Predictive Control, May 2024. arXiv: 2405 . 09197 [cs, math].
- [13] M. Neunert, M. St¨auble, M. Giftthaler, et al., "Whole-Body Nonlinear Model Predictive Control Through Contacts for Quadrupeds," IEEE Robotics and Automation Letters, vol. 3, no. 3, pp. 1458-1465, Jul. 2018, ISSN: 2377-3766. DOI: 10.1109/LRA.2018.2800124.
- [14] J.-P. Sleiman, F. Farshidian, M. V. Minniti, and M. Hutter, "A Unified MPC Framework for Whole-Body Dynamic Locomotion and Manipulation," IEEE Robotics and Automation Letters, vol. 6, no. 3, pp. 4688-4695, Jul. 2021, ISSN: 2377-3766. DOI: 10.1109/LRA.2021. 3068908.
- [15] C. Mastalli, S. P. Chhatoi, T. Corb´eres, S. Tonneau, and S. Vijayakumar, "Inverse-Dynamics MPC via Nullspace Resolution," IEEE Transactions on Robotics, pp. 1-20, 2023, ISSN: 1941-0468. DOI: 10. 1109/TRO.2023.3262186.
- [16] J. Koenemann, A. Del Prete, Y. Tassa, et al., "Whole-body modelpredictive control applied to the HRP-2 humanoid," in 2015 IEEE/RSJ International Conference on Intelligent Robots and Systems (IROS), Sep. 2015, pp. 3346-3351. DOI: 10.1109/IROS.2015.7353843.
- [17] E. Dantec, M. Naveau, P. Fernbach, et al., "Whole-Body Model Predictive Control for Biped Locomotion on a Torque-Controlled Humanoid Robot," in 2022 IEEE-RAS 21st International Conference on Humanoid Robots (Humanoids), Ginowan, Japan: IEEE, Nov. 2022, pp. 638-644, ISBN: 9798350309799. DOI: 10.1109/Humanoids53995. 2022.10000129.
- [18] G. Frison and M. Diehl, "HPIPM: A high-performance quadratic programming framework for model predictive control*," IFACPapersOnLine, 21st IFAC World Congress, vol. 53, no. 2, pp. 6563-6569, Jan. 2020, ISSN: 2405-8963. DOI: 10.1016/j.ifacol.2020.12.073.
- [19] R. Schwan, Y. Jiang, D. Kuhn, and C. N. Jones, PIQP: A Proximal Interior-Point Quadratic Programming Solver, Sep. 2023. DOI: 10 . 48550/arXiv.2304.00290. arXiv: 2304.00290 [math].
- [20] A. Bambade, F. Schramm, S. E. Kazdadi, S. Caron, A. Taylor, and J. Carpentier, "PROXQP: An Efficient and Versatile Quadratic Programming Solver for Real-Time Robotics Applications and Beyond,"
- [21] W. Jallet, A. Bambade, E. Arlaud, S. El-Kazdadi, N. Mansard, and J. Carpentier, "PROXDDP: Proximal Constrained Trajectory Optimization,"
- [22] T. A. Howell, B. E. Jackson, and Z. Manchester, "ALTRO: A Fast Solver for Constrained Trajectory Optimization," in 2019 IEEE/RSJ International Conference on Intelligent Robots and Systems (IROS), Nov. 2019, pp. 7674-7679. DOI: 10.1109/IROS40897.2019.8967788.
- [23] J.-R. Chiu, J.-P. Sleiman, M. Mittal, F. Farshidian, and M. Hutter, "A Collision-Free MPC for Whole-Body Dynamic Locomotion and Manipulation," in 2022 International Conference on Robotics and Automation (ICRA), Philadelphia, PA, USA: IEEE, May 2022, pp. 4686-4693, ISBN: 978-1-72819-681-7. DOI: 10.1109/ICRA46639. 2022.9812280.
- [24] J.-P. Sleiman, F. Farshidian, and M. Hutter, "Constraint Handling in Continuous-Time DDP-Based Model Predictive Control," in 2021 IEEE International Conference on Robotics and Automation (ICRA), May 2021, pp. 8209-8215. DOI: 10.1109/ICRA48506.2021.9560795.
- [25] S. Boyd, "Distributed Optimization and Statistical Learning via the Alternating Direction Method of Multipliers," Foundations and Trends® in Machine Learning, vol. 3, no. 1, pp. 1-122, 2010, ISSN: 1935-8237, 1935-8245. DOI: 10.1561/2200000016.
- [26] R. Budhiraja, J. Carpentier, and N. Mansard, "Dynamics Consensus between Centroidal and Whole-Body Models for Locomotion of Legged Robots," in 2019 International Conference on Robotics and Automation (ICRA), May 2019, pp. 6727-6733. DOI: 10.1109/ICRA. 2019.8793878.
- [27] A. Meduri, P. Shah, J. Viereck, M. Khadiv, I. Havoutis, and L. Righetti, "BiConMP: A Nonlinear Model Predictive Control Framework for Whole Body Motion Planning," IEEE Transactions on Robotics, vol. 39, no. 2, pp. 905-922, Apr. 2023, ISSN: 1552-3098, 1941-0468. DOI: 10.1109/TRO.2022.3228390.
- [28] G. Bravo-Palacios and P. M. Wensing, "Large-Scale ADMM-based CoDesign of Legged Robots," in 2022 IEEE/RSJ International Conference on Intelligent Robots and Systems (IROS), Oct. 2022, pp. 8842-8849. DOI: 10.1109/IROS47612.2022.9981641.
- [29] A. Aydinoglu and M. Posa, "Real-Time Multi-Contact Model Predictive Control via ADMM," in 2022 International Conference on Robotics and Automation (ICRA), May 2022, pp. 3414-3421. DOI: 10.1109/ICRA46639.2022.9811957.
- [30] B. Stellato, G. Banjac, P. Goulart, A. Bemporad, and S. Boyd, "OSQP: An operator splitting solver for quadratic programs," Mathematical Programming Computation, vol. 12, no. 4, pp. 637-672, Dec. 2020, ISSN: 1867-2949, 1867-2957. DOI: 10.1007/s12532-020-00179-2.
- [31] J. A. E. Andersson, J. Gillis, G. Horn, J. B. Rawlings, and M. Diehl, "CasADi: A software framework for nonlinear optimization and optimal control," Mathematical Programming Computation, vol. 11, no. 1, pp. 1-36, Mar. 2019, ISSN: 1867-2949, 1867-2957. DOI: 10. 1007/s12532-018-0139-4.
- [32] R. Verschueren, G. Frison, D. Kouzoupis, et al., "Acados-a modular open-source framework for fast embedded optimal control," Mathematical Programming Computation, vol. 14, no. 1, pp. 147-183, Mar. 2022, ISSN: 1867-2957. DOI: 10.1007/s12532-021-00208-8.
- [33] A. Jordana, S. Kleff, A. Meduri, J. Carpentier, N. Mansard, and L. Righetti, "Stagewise Implementations of Sequential Quadratic Programming for Model-Predictive Control," hal-04330251, Dec. 2023.
- [34] G. Bledt and S. Kim, "Implementing Regularized Predictive Control for Simultaneous Real-Time Footstep and Ground Reaction Force Optimization," in 2019 IEEE/RSJ International Conference on Intelligent Robots and Systems (IROS), Nov. 2019, pp. 6316-6323. DOI: 10.1109/ IROS40897.2019.8968031.
- [35] Q. Nguyen and K. Sreenath, "Exponential Control Barrier Functions for enforcing high relative-degree safety-critical constraints," in 2016 American Control Conference (ACC), Jul. 2016, pp. 322-328. DOI: 10.1109/ACC.2016.7524935.
- [36] A. D. Ames, S. Coogan, M. Egerstedt, G. Notomista, K. Sreenath, and P. Tabuada, "Control Barrier Functions: Theory and Applications," in 2019 18th European Control Conference (ECC), Naples, Italy: IEEE, Jun. 2019, pp. 3420-3431, ISBN: 978-3-907144-00-8. DOI: 10.23919/ ECC.2019.8796030.
- [37] A. SaLoutos, E. Stanger-Joncs, Y. Ding, M. Chignoli, and S. Kim, "Design and Development of the MIT Humanoid: A Dynamic and Robust Research Platform," in 2023 IEEE-RAS 22nd International Conference on Humanoid Robots (Humanoids), Dec. 2023, pp. 1-8. DOI: 10.1109/Humanoids57100.2023.10375199.
- [38] A. Jain, "Recursive Algorithms Using Local Constraint Embedding for Multibody System Dynamics." DOI: 10.1115/DETC2009-87663.
- [39] M. Chignoli, N. Adrian, S. Kim, and P. M. Wensing, Recursive RigidBody Dynamics Algorithms for Systems with Kinematic Loops, Nov. 2023. DOI: 10.48550/arXiv.2311.13732. arXiv: 2311.13732 [cs].
- [40] G. Bledt, M. J. Powell, B. Katz, J. Di Carlo, P. M. Wensing, and S. Kim, "MIT Cheetah 3: Design and Control of a Robust, Dynamic Quadruped Robot," in 2018 IEEE/RSJ International Conference on Intelligent Robots and Systems (IROS), Oct. 2018, pp. 2245-2252. DOI: 10.1109/IROS.2018.8593885.
- [41] MIT Biomimetic Robotics Lab, Mit-biomimetics/Cheetah-Software, https://github.com/mit-biomimetics/Cheetah-Software, 2019.
- [42] A. Reuther, J. Kepner, C. Byun, et al., "Interactive Supercomputing on 40,000 Cores for Machine Learning and Data Analysis," in 2018 IEEE High Performance Extreme Computing Conference (HPEC), Sep. 2018, pp. 1-6. DOI: 10.1109/HPEC.2018.8547629.