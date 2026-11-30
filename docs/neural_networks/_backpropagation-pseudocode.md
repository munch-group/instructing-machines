# The backpropagation algorithm in pseudocode

Notes to go with the backpropagation section of `training.qmd`. They are not part of the book: the leading underscore keeps Quarto from rendering the file. The notation follows the network widget and `training.qmd`. Each neuron subtracts a threshold $\theta$ from its weighted input and applies an activation function $f$. The loss is the squared error $(y - t)^2$, averaged over the training examples, and $\eta$ is the learning rate.


## Notation

| Symbol | Meaning |
| --- | --- |
| $K$ | number of layers of neurons (the inputs are layer $0$, the output layer is layer $K$) |
| $n_k$ | number of neurons in layer $k$ ($n_0$ is the number of inputs) |
| $a^{(k)}_j$ | value of neuron $j$ in layer $k$, with $a^{(0)}_j = x_j$ |
| $w^{(k)}_{ji}$ | weight on the edge from neuron $i$ in layer $k-1$ to neuron $j$ in layer $k$ |
| $\theta^{(k)}_j$ | threshold of neuron $j$ in layer $k$ |
| $z^{(k)}_j$ | weighted input of neuron $j$ in layer $k$: $z^{(k)}_j = \sum_i w^{(k)}_{ji}\, a^{(k-1)}_i - \theta^{(k)}_j$ |
| $f_k,\ f_k'$ | activation function of layer $k$ and its derivative ($f_k$ can be the identity, with $f_k' = 1$) |
| $\delta^{(k)}_j$ | slope of the loss with respect to the weighted input: $\delta^{(k)}_j = \partial L / \partial z^{(k)}_j$ |
| $(x, t)$ | one training example: an input vector $x$ and a target vector $t$ |
| $\eta$ | learning rate |

## Algorithm 1: Forward pass

$$
\begin{array}{rll}
  & \textbf{procedure } \text{FORWARD}(x, w, \theta) & \\
1 & \textbf{for } i \gets 1 \textbf{ to } n_0 \textbf{ do} & \\
2 & \quad a^{(0)}_i \gets x_i & \triangleright\ \text{the inputs are layer } 0 \\
3 & \textbf{for } k \gets 1 \textbf{ to } K \textbf{ do} & \triangleright\ \text{layers, from input to output} \\
4 & \quad \textbf{for } j \gets 1 \textbf{ to } n_k \textbf{ do} & \\
5 & \quad\quad z^{(k)}_j \gets \sum_{i=1}^{n_{k-1}} w^{(k)}_{ji}\, a^{(k-1)}_i - \theta^{(k)}_j & \\
6 & \quad\quad a^{(k)}_j \gets f_k\big(z^{(k)}_j\big) & \\
7 & \textbf{return } a, z & \triangleright\ \text{the network's output is } a^{(K)}
\end{array}
$$

## Algorithm 2: Backward pass (backpropagation)

$$
\begin{array}{rll}
   & \textbf{procedure } \text{BACKPROP}(x, t, w, \theta) & \\
 1 & a, z \gets \text{FORWARD}(x, w, \theta) & \\
 2 & \textbf{for } j \gets 1 \textbf{ to } n_K \textbf{ do} & \triangleright\ \text{output layer} \\
 3 & \quad \delta^{(K)}_j \gets 2\big(a^{(K)}_j - t_j\big)\, f_K'\big(z^{(K)}_j\big) & \triangleright\ \partial L/\partial a^{(K)}_j \text{ times the activation's slope} \\
 4 & \textbf{for } k \gets K-1 \textbf{ downto } 1 \textbf{ do} & \triangleright\ \text{hidden layers, from output to input} \\
 5 & \quad \textbf{for } i \gets 1 \textbf{ to } n_k \textbf{ do} & \\
 6 & \quad\quad \delta^{(k)}_i \gets f_k'\big(z^{(k)}_i\big) \sum_{j=1}^{n_{k+1}} w^{(k+1)}_{ji}\, \delta^{(k+1)}_j & \triangleright\ \text{sum over the children } j \\
 7 & \textbf{for } k \gets 1 \textbf{ to } K \textbf{ do} & \triangleright\ \text{slopes of the parameters} \\
 8 & \quad \textbf{for } j \gets 1 \textbf{ to } n_k \textbf{ do} & \\
 9 & \quad\quad \textbf{for } i \gets 1 \textbf{ to } n_{k-1} \textbf{ do} & \\
10 & \quad\quad\quad g^{(k)}_{ji} \gets \delta^{(k)}_j\, a^{(k-1)}_i & \triangleright\ \partial L/\partial w^{(k)}_{ji}\text{: child's } \delta \text{ times parent's value} \\
11 & \quad\quad h^{(k)}_j \gets -\delta^{(k)}_j & \triangleright\ \partial L/\partial \theta^{(k)}_j \text{ (} \theta \text{ is subtracted, hence the sign)} \\
12 & \textbf{return } g, h &
\end{array}
$$

Line 3 starts the backward pass at the loss, $L = \sum_j \big(a^{(K)}_j - t_j\big)^2$, whose slope with respect to the output $a^{(K)}_j$ is $2\big(a^{(K)}_j - t_j\big)$. Line 6 is the only step that moves backward through the network: a neuron's $\delta$ collects the $\delta$ of every neuron it feeds, each multiplied by the weight that connects them, and is then multiplied by the slope of the neuron's own activation function. Line 10 is the rule from the text: the slope for a weight is the $\delta$ of the neuron it feeds into, times the value that travels along the weight.

## Algorithm 3: Training by gradient descent

$$
\begin{array}{rll}
  & \textbf{procedure } \text{TRAIN}(D, w, \theta, \eta, S) & \triangleright\ D \text{ holds } N \text{ examples; } S \text{ steps} \\
1 & \textbf{for } s \gets 1 \textbf{ to } S \textbf{ do} & \\
2 & \quad G \gets 0;\ H \gets 0 & \triangleright\ \text{same shapes as } w \text{ and } \theta \\
3 & \quad \textbf{for each } (x, t) \in D \textbf{ do} & \\
4 & \quad\quad g, h \gets \text{BACKPROP}(x, t, w, \theta) & \\
5 & \quad\quad G \gets G + g / N & \triangleright\ \text{average the slopes over the examples,} \\
6 & \quad\quad H \gets H + h / N & \triangleright\ \text{since the loss is the average} \\
7 & \quad w \gets w - \eta\, G & \triangleright\ \text{one step downhill for every weight} \\
8 & \quad \theta \gets \theta - \eta\, H & \triangleright\ \text{and every threshold} \\
9 & \textbf{return } w, \theta &
\end{array}
$$

Lines 3 to 6 use the whole training set for every step. Stochastic gradient descent instead runs lines 2 to 8 on a small random batch of examples at a time, which is what is done in practice.

## The special case: a chain of single neurons

With one neuron per layer, every sum has a single term and the neuron indices $i$ and $j$ drop out, so we write $a_k$, $z_k$, $w_k$, $\theta_k$ and $\delta_k$. This is the case in the two-neuron example in `training.qmd`, and the case in which the two rules "multiply by the weight going back" and "child's slope times parent's value" hold:

$$
\begin{array}{rll}
   & \textbf{procedure } \text{BACKPROP-CHAIN}(x, t, w, \theta) & \triangleright\ \text{chain } x = a_0 \to a_1 \to \dots \to a_K \\
 1 & a_0 \gets x & \\
 2 & \textbf{for } k \gets 1 \textbf{ to } K \textbf{ do} & \triangleright\ \text{forward pass} \\
 3 & \quad z_k \gets w_k\, a_{k-1} - \theta_k & \\
 4 & \quad a_k \gets f_k(z_k) & \\
 5 & \delta_K \gets 2\,(a_K - t)\, f_K'(z_K) & \\
 6 & \textbf{for } k \gets K-1 \textbf{ downto } 1 \textbf{ do} & \triangleright\ \text{backward pass} \\
 7 & \quad \delta_k \gets f_k'(z_k)\, w_{k+1}\, \delta_{k+1} & \\
 8 & \textbf{for } k \gets 1 \textbf{ to } K \textbf{ do} & \\
 9 & \quad g_k \gets \delta_k\, a_{k-1} & \triangleright\ \partial L/\partial w_k \\
10 & \quad h_k \gets -\delta_k & \triangleright\ \partial L/\partial \theta_k \\
11 & \textbf{return } g, h &
\end{array}
$$

Without activation functions ($f_k' = 1$) and thresholds, line 7 becomes $\delta_k \gets w_{k+1}\, \delta_{k+1}$. That is the rule "multiply the child's slope by the connecting weight". With an activation function, the factor $f_k'(z_k)$ has to be included as well.

## A check on the worked example

The two-neuron chain in `training.qmd` has $x = 1$, $w_1 = 2$, $w_2 = 1$, $t = 4$, no thresholds, and no activation functions ($f' = 1$). BACKPROP-CHAIN gives:

| Line | Computation | Value |
| --- | --- | --- |
| 3–4, $k = 1$ | $a_1 = h = w_1\, x = 2 \cdot 1$ | $2$ |
| 3–4, $k = 2$ | $a_2 = y = w_2\, h = 1 \cdot 2$ | $2$ |
| 5 | $\delta_2 = 2\,(y - t) = 2\,(2 - 4)$ | $-4$ |
| 7, $k = 1$ | $\delta_1 = w_2\, \delta_2 = 1 \cdot (-4)$ | $-4$ |
| 9, $k = 1$ | $\partial L/\partial w_1 = \delta_1\, x = -4 \cdot 1$ | $-4$ |
| 9, $k = 2$ | $\partial L/\partial w_2 = \delta_2\, h = -4 \cdot 2$ | $-8$ |

These are the same numbers as in the text and in the backward-pass figure.
