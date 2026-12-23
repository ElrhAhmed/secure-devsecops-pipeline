# Two public subnets in two data centres. Private subnets would need a NAT
# gateway, which costs about as much as the servers of this small cluster
resource "aws_vpc" "main" {
  # checkov:skip=CKV2_AWS_11:Flow logs cost money and this cluster lives for a short time
  cidr_block           = "10.0.0.0/16"
  enable_dns_hostnames = true

  tags = { Name = var.name }
}

# The default group allows traffic between its members. Without rules it allows nothing
resource "aws_default_security_group" "main" {
  vpc_id = aws_vpc.main.id
}

resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id

  tags = { Name = var.name }
}

resource "aws_subnet" "public" {
  # checkov:skip=CKV_AWS_130:Servers need a public address to reach the internet without a NAT gateway
  for_each = { a = "10.0.0.0/20", b = "10.0.16.0/20" }

  vpc_id                  = aws_vpc.main.id
  cidr_block              = each.value
  availability_zone       = "${var.region}${each.key}"
  map_public_ip_on_launch = true

  tags = {
    Name = "${var.name}-${each.key}"
    # Kubernetes places the load balancer in subnets with this tag
    "kubernetes.io/role/elb" = "1"
  }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main.id
  }

  tags = { Name = var.name }
}

resource "aws_route_table_association" "public" {
  for_each = aws_subnet.public

  subnet_id      = each.value.id
  route_table_id = aws_route_table.public.id
}
