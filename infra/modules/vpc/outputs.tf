output "current_region"{
  value = data.aws_region.current.region
}

output "vpc_id"{
  value = aws_vpc.main.id
}

output "public_subnet_ids"{
  value = aws_subnet.public[*].id
}

output "private_subnet_ids"{
  value = aws_subnet.private[*].id
}

output "isolated_subnet_ids"{
  value = aws_subnet.isolated[*].id
}