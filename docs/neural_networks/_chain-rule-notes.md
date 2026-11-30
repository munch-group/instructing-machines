# How the two-neuron backpropagation example maps onto the chain rule

Notes on the worked example in `training.qmd` (the two-neuron chain and the paragraph ending "In mathematics, this way of combining slopes along a chain is called the *chain rule*"). They are not part of the book. The leading underscore keeps Quarto from rendering the file.

The text never writes a derivative, but every number in it is one. In the text, "the slope for $a$" always means the derivative of the **loss** with respect to $a$, written $\partial L/\partial a$. Each "nudging $a$ changes $b$ by $k$ times as much" is a **local** derivative $\partial b/\partial a$. The chain rule says you multiply local derivatives along the path from the parameter to the loss.

## The chain rule

A derivative answers one question: if I nudge the input a little, how many times as much does the output change? If $y = 3x$, then $dy/dx = 3$: nudge $x$ by $0.01$ and $y$ moves by $0.03$.

The chain rule covers the case where one quantity feeds into the next. Suppose $x$ determines $y$, and $y$ determines $z$:

$$
x \;\rightarrow\; y = g(x) \;\rightarrow\; z = f(y)
$$

A nudge $\Delta x$ changes $y$ by about $\dfrac{dy}{dx}\,\Delta x$. That change in $y$ is itself a nudge, and it changes $z$ by about $\dfrac{dz}{dy}$ times as much. So the two amplification factors multiply:

$$
\frac{dz}{dx} = \frac{dz}{dy} \cdot \frac{dy}{dx}
$$

It is the same as gears: if the second wheel turns 3 times as fast as the first, and the third turns 6 times as fast as the second, the third turns 18 times as fast as the first.

A small example with those numbers. Let $y = 3x$ and $z = y^2$, and take $x = 1$, so $y = 3$ and $z = 9$.

- $\dfrac{dy}{dx} = 3$
- $\dfrac{dz}{dy} = 2y = 6$
- $\dfrac{dz}{dx} = 6 \times 3 = 18$

Check by nudging: $x = 1.01$ gives $y = 3.03$ and $z = 9.1809$, a change of $0.1809$, which is about $18 \times 0.01$. Check by substituting: $z = (3x)^2 = 9x^2$, so $dz/dx = 18x = 18$.

Three things carry over to the network example below.

- **Each factor is evaluated at the current values.** $dz/dy = 2y$ is $6$ only because $y$ is currently $3$. This is why the forward pass has to run first: it produces the values that the local derivatives depend on.
- **Longer chains just get more factors.** With $x \rightarrow y \rightarrow z \rightarrow L$, $\dfrac{dL}{dx} = \dfrac{dL}{dz} \cdot \dfrac{dz}{dy} \cdot \dfrac{dy}{dx}$: one local derivative per link.
- **With several inputs, write $\partial$ instead of $d$.** $\partial y/\partial w_2$ means "nudge $w_2$ and hold everything else fixed". The rule itself is unchanged.

The example below has a single path from each weight to the loss. When a quantity reaches the loss along several paths, as $w_1$ does in a network with more than one neuron in a later layer, you multiply along each path and add the paths together.

## The chain

$$
x \;\rightarrow\; h = w_1 x \;\rightarrow\; y = w_2 h \;\rightarrow\; L = (y - t)^2
$$

with $x = 1$, $w_1 = 2$, $w_2 = 1$, $t = 4$, so $h = 2$, $y = 2$ and $L = 4$.

## Each step in the worked example

| Text says | Derivative | Chain rule | Value |
| --- | --- | --- | --- |
| "the slope with respect to $y$ is $2(y - t)$" | $\dfrac{\partial L}{\partial y}$ | (starting point, a local derivative of the loss) | $2(2 - 4) = -4$ |
| "nudging $w_2$ changes $y$ by $h$ times as much" | $\dfrac{\partial y}{\partial w_2} = h$ | local | $2$ |
| "slope for $w_2$ is the slope for $y$ times $h$" | $\dfrac{\partial L}{\partial w_2}$ | $\dfrac{\partial L}{\partial y} \cdot \dfrac{\partial y}{\partial w_2}$ | $-4 \times 2 = -8$ |
| "nudging $h$ changes $y$ by $w_2$ times as much" | $\dfrac{\partial y}{\partial h} = w_2$ | local | $1$ |
| "slope for $h$ is $-4 \times w_2$" | $\dfrac{\partial L}{\partial h}$ | $\dfrac{\partial L}{\partial y} \cdot \dfrac{\partial y}{\partial h}$ | $-4 \times 1 = -4$ |
| "nudging $w_1$ changes $h$ by $x$ times as much" | $\dfrac{\partial h}{\partial w_1} = x$ | local | $1$ |
| "slope for $w_1$ is the slope for $h$ times $x$" | $\dfrac{\partial L}{\partial w_1}$ | $\dfrac{\partial L}{\partial h} \cdot \dfrac{\partial h}{\partial w_1}$ | $-4 \times 1 = -4$ |

If you expand the last line in full, you get the whole chain for $w_1$:

$$
\frac{\partial L}{\partial w_1}
= \frac{\partial L}{\partial y} \cdot \frac{\partial y}{\partial h} \cdot \frac{\partial h}{\partial w_1}
= (-4)(1)(1) = -4
$$

## How this maps onto the backward pass

- **The blue arrows in the backward-pass figure** (`fig-backprop-backward`) carry $\partial L/\partial(\text{neuron})$: first $\partial L/\partial y$, then $\partial L/\partial h$. Passing the slope back across a weight means multiplying by that edge's local derivative $\partial y/\partial h = w_2$. That is the "in proportion to the weight that connects them" phrase.
- **The slope for a weight** is $\partial L/\partial(\text{neuron it feeds})$ times $\partial(\text{neuron})/\partial(\text{weight})$. Because the neuron computes $\text{weight} \times \text{input}$, that local derivative is just the input value. This is the caption's "the value that travels along the weight": $h$ for $w_2$ and $x$ for $w_1$.
- **"Each layer doing a little local multiplication"** describes how backpropagation computes the chain rule efficiently. $\partial L/\partial h$ is computed once and reused for everything to its left, so you never re-expand the full product.

## The activation paragraph that follows

With an activation function, $h = f(z)$ with $z = w_1 x$, and the chain gets one more link:

$$
\frac{\partial L}{\partial w_1}
= \frac{\partial L}{\partial h} \cdot f'(z) \cdot \frac{\partial z}{\partial w_1}
$$

That $f'(z)$ is "the slope of the activation function enters as an additional factor". It also explains the next three points:

- A step function has $f' = 0$, which zeroes the whole product.
- Sigmoid has $f' \le 0.25$, and many such factors shrink the product toward zero.
- ReLU has $f' = 1$ when the neuron is active and $f' = 0$ when it is silent.
