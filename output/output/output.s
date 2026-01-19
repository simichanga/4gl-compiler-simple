	.text
	.def	@feat.00;
	.scl	3;
	.type	0;
	.endef
	.globl	@feat.00
.set @feat.00, 0
	.file	"output.ll"
	.def	display_string;
	.scl	2;
	.type	32;
	.endef
	.globl	display_string                  # -- Begin function display_string
	.p2align	4, 0x90
display_string:                         # @display_string
.seh_proc display_string
# %bb.0:                                # %entry
	subq	$40, %rsp
	.seh_stackalloc 40
	.seh_endprologue
	movq	%rcx, %rdx
	leaq	fmt_str(%rip), %rcx
	callq	printf
	nop
	addq	$40, %rsp
	retq
	.seh_endproc
                                        # -- End function
	.def	newline;
	.scl	2;
	.type	32;
	.endef
	.globl	newline                         # -- Begin function newline
	.p2align	4, 0x90
newline:                                # @newline
.seh_proc newline
# %bb.0:                                # %entry
	subq	$40, %rsp
	.seh_stackalloc 40
	.seh_endprologue
	leaq	fmt_newline(%rip), %rcx
	callq	printf
	nop
	addq	$40, %rsp
	retq
	.seh_endproc
                                        # -- End function
	.def	main;
	.scl	2;
	.type	32;
	.endef
	.globl	main                            # -- Begin function main
	.p2align	4, 0x90
main:                                   # @main
.seh_proc main
# %bb.0:                                # %entry
	subq	$40, %rsp
	.seh_stackalloc 40
	.seh_endprologue
	leaq	str.3471592106821341787(%rip), %rcx
	callq	display_string
	callq	newline
	xorl	%eax, %eax
	addq	$40, %rsp
	retq
	.seh_endproc
                                        # -- End function
	.section	.rdata,"dr"
str.3471592106821341787:                # @str.3471592106821341787
	.asciz	"Hello World"

fmt_str:                                # @fmt_str
	.asciz	"%s"

fmt_newline:                            # @fmt_newline
	.asciz	"\n"

